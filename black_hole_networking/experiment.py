from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from typing import Any

from .models import (
    CorrelatedEvent,
    Estimate,
    HorizonZone,
    KnowledgeState,
    Node,
    Observation,
    ObserverAgent,
    Reachability,
    SimulationConfig,
)


@dataclass(frozen=True)
class _QueuedObservation:
    observation: Observation
    ready_step: int


def _make_registry(config: SimulationConfig) -> tuple[list[Node], list[ObserverAgent]]:
    region_count = min(3, config.node_count)
    nodes = [
        Node(
            node_id=f"node-{index:03d}",
            region=f"region-{index % region_count:02d}",
            criticality=1.0 if index == 0 else 0.5,
        )
        for index in range(config.node_count)
    ]
    agents = [
        ObserverAgent(
            agent_id=f"agent-{index:02d}",
            region=f"region-{index % region_count:02d}",
            failure_domain=f"observer-path-{index:02d}",
        )
        for index in range(config.agent_count)
    ]
    return nodes, agents


def _failure_active(config: SimulationConfig, step: int) -> bool:
    return config.fault_start <= step < config.fault_start + config.fault_duration


def _truth_for_node(config: SimulationConfig, node: Node, step: int) -> dict[str, bool]:
    active = _failure_active(config, step)
    service_available = not (
        active
        and (
            (config.scenario == "node-outage" and node.node_id == "node-000")
            or (config.scenario == "correlated-outage" and node.region == "region-00")
        )
    )
    observation_path_available = not (
        active and config.scenario == "region-partition" and node.region == "region-00"
    )
    return {
        "service_available": service_available,
        "observation_path_available": observation_path_available,
        "reachable": service_available and observation_path_available,
    }


def _make_observations(
    config: SimulationConfig,
    nodes: list[Node],
    agents: list[ObserverAgent],
) -> tuple[list[Observation], int, int, int]:
    rng = random.Random(config.seed)
    delivered: list[Observation] = []
    pending: dict[str, list[_QueuedObservation]] = {agent.agent_id: [] for agent in agents}
    generated_count = 0
    dropped_from_buffer = 0

    for step in range(config.steps):
        for agent in agents:
            local_batch: list[_QueuedObservation] = []
            for node in nodes:
                truth = _truth_for_node(config, node, step)
                path_works = truth["observation_path_available"]
                responded = (
                    truth["service_available"]
                    and path_works
                    and rng.random() >= config.packet_loss
                )
                observation = Observation(
                    observation_id=f"{agent.agent_id}:{node.node_id}:{step:04d}",
                    node_id=node.node_id,
                    agent_id=agent.agent_id,
                    observed_step=step,
                    received_step=-1,
                    responded=responded,
                )
                ready_step = step + rng.randint(0, config.max_delay_steps)
                local_batch.append(_QueuedObservation(observation, ready_step))
                generated_count += 1

            agent_buffer = pending[agent.agent_id]
            for queued in local_batch:
                if len(agent_buffer) >= config.max_buffered_observations:
                    # Preserve the more recent sample when the local buffer is full.
                    agent_buffer.pop(0)
                    dropped_from_buffer += 1
                agent_buffer.append(queued)

            core_connected = rng.random() >= config.core_link_loss
            if core_connected:
                retained: list[_QueuedObservation] = []
                for queued in agent_buffer:
                    if queued.ready_step <= step:
                        delivered.append(replace(queued.observation, received_step=step))
                    else:
                        retained.append(queued)
                pending[agent.agent_id] = retained

    buffered_at_end = sum(len(queue) for queue in pending.values())
    delivered.sort(key=lambda item: (item.received_step, item.observed_step, item.agent_id, item.node_id))
    return delivered, generated_count, dropped_from_buffer, buffered_at_end


def _correlated_gap_events(
    observations: list[Observation], nodes: list[Node], config: SimulationConfig
) -> list[CorrelatedEvent]:
    node_by_id = {node.node_id: node for node in nodes}
    region_nodes: dict[str, set[str]] = defaultdict(set)
    for node in nodes:
        region_nodes[node.region].add(node.node_id)
    grouped: dict[tuple[str, int], list[Observation]] = defaultdict(list)
    for observation in observations:
        grouped[(node_by_id[observation.node_id].region, observation.observed_step)].append(observation)

    candidates: list[CorrelatedEvent] = []
    regions = sorted(region_nodes)
    for region in regions:
        expected = len(region_nodes[region]) * config.agent_count
        if len(region_nodes[region]) < 2 or expected == 0:
            continue
        for step in range(config.steps):
            rows = grouped.get((region, step), [])
            # Do not call a gap from a partial delivery batch.
            if len(rows) < math.ceil(expected * 0.75):
                continue
            miss_fraction = sum(not row.responded for row in rows) / len(rows)
            other_rows = [
                row
                for other_region in regions
                if other_region != region
                for row in grouped.get((other_region, step), [])
            ]
            other_response_fraction = (
                sum(row.responded for row in other_rows) / len(other_rows) if other_rows else 0.0
            )
            if miss_fraction >= 0.75 and other_response_fraction >= 0.50:
                candidates.append(
                    CorrelatedEvent(
                        kind="regional_observability_gap",
                        region=region,
                        observed_step=step,
                        detected_step=max(row.received_step for row in rows),
                        missing_fraction=round(miss_fraction, 4),
                        note=(
                            "Perdas simultâneas na região sugerem uma condição compartilhada; "
                            "os dados não determinam a causa."
                        ),
                    )
                )
    return sorted(candidates, key=lambda event: (event.detected_step, event.region, event.observed_step))


def _posterior_unavailable(
    evidence: list[Observation], config: SimulationConfig
) -> float:
    if not evidence:
        return 0.5

    prior = config.prior_unavailable
    log_odds = math.log(prior / (1.0 - prior))
    epsilon = 1e-9
    p_response_online = min(max(1.0 - config.packet_loss, epsilon), 1.0 - epsilon)
    p_no_response_online = 1.0 - p_response_online
    p_response_unavailable = config.assumed_response_if_unavailable
    p_no_response_unavailable = 1.0 - p_response_unavailable

    for observation in evidence:
        if observation.responded:
            likelihood_ratio = max(p_response_unavailable, epsilon) / p_response_online
        else:
            likelihood_ratio = p_no_response_unavailable / max(p_no_response_online, epsilon)
        log_odds += math.log(max(likelihood_ratio, epsilon))

    if log_odds >= 40:
        return 1.0
    if log_odds <= -40:
        return 0.0
    return 1.0 / (1.0 + math.exp(-log_odds))


def _estimate_node(
    node: Node,
    step: int,
    observations: list[Observation],
    gap_events: list[CorrelatedEvent],
    config: SimulationConfig,
) -> Estimate:
    active_gaps = {
        (event.region, event.observed_step)
        for event in gap_events
        if event.detected_step <= step
    }
    usable = [
        observation
        for observation in observations
        if observation.node_id == node.node_id
        and observation.received_step <= step
        and step - observation.observed_step <= config.freshness_window_steps
        and not (
            (node.region, observation.observed_step) in active_gaps
            and not observation.responded
        )
    ]

    latest_by_agent: dict[str, Observation] = {}
    for observation in usable:
        previous = latest_by_agent.get(observation.agent_id)
        if previous is None or observation.observed_step > previous.observed_step:
            latest_by_agent[observation.agent_id] = observation
    evidence = list(latest_by_agent.values())
    last_observation_step = max((item.observed_step for item in evidence), default=None)
    evidence_ids = tuple(sorted(item.observation_id for item in evidence))
    current_evidence = [item for item in evidence if item.observed_step == step]
    current_gap = (node.region, step) in active_gaps
    probability_unavailable = (
        0.5 if current_gap else _posterior_unavailable(current_evidence, config)
    )

    if current_gap:
        reachability = Reachability.UNKNOWN
        knowledge = KnowledgeState.UNKNOWN
        confidence = 0.5
    elif current_evidence and any(item.responded for item in current_evidence):
        reachability = Reachability.REACHABLE
        knowledge = KnowledgeState.OBSERVED
        confidence = 1.0
    else:
        independent_misses = sum(not item.responded for item in current_evidence)
        if (
            independent_misses >= config.minimum_independent_agents
            and probability_unavailable >= config.inference_threshold
        ):
            reachability = Reachability.UNAVAILABLE
            knowledge = KnowledgeState.INFERRED
            confidence = probability_unavailable
        else:
            reachability = Reachability.UNKNOWN
            knowledge = KnowledgeState.UNKNOWN
            confidence = 0.5

    age = None if last_observation_step is None else step - last_observation_step
    if not evidence:
        zone = HorizonZone.OUTSIDE
    elif knowledge == KnowledgeState.OBSERVED and last_observation_step == step:
        zone = HorizonZone.INSIDE
    else:
        zone = HorizonZone.FRONTIER

    return Estimate(
        step=step,
        node_id=node.node_id,
        reachability=reachability,
        knowledge=knowledge,
        horizon_zone=zone,
        confidence=round(confidence, 6),
        probability_unavailable=round(probability_unavailable, 6),
        last_observation_step=last_observation_step,
        evidence_ids=evidence_ids,
    )


def _binary_entropy(probability: float) -> float:
    if probability <= 0.0 or probability >= 1.0:
        return 0.0
    return -probability * math.log2(probability) - (1.0 - probability) * math.log2(1.0 - probability)


def _hoc_metrics(
    step: int,
    nodes: list[Node],
    estimates: list[Estimate],
    observations_by_node: dict[str, list[Observation]],
    generated_count: int,
    dropped_count: int,
    buffered_count: int,
    config: SimulationConfig,
) -> dict[str, Any]:
    estimate_by_id = {estimate.node_id: estimate for estimate in estimates}
    inside_count = sum(item.horizon_zone == HorizonZone.INSIDE for item in estimates)
    frontier_count = sum(item.horizon_zone == HorizonZone.FRONTIER for item in estimates)
    outside_count = sum(item.horizon_zone == HorizonZone.OUTSIDE for item in estimates)
    freshness_values: list[float] = []
    for node in nodes:
        positives = [
            item
            for item in observations_by_node.get(node.node_id, [])
            if item.responded and item.received_step <= step
        ]
        latest_positive = max(positives, key=lambda item: item.observed_step, default=None)
        if latest_positive is None:
            freshness_values.append(0.0)
        else:
            age = max(0, step - latest_positive.observed_step)
            freshness_values.append(max(0.0, 1.0 - age / (config.freshness_window_steps + 1)))

    uncertainty = sum(
        _binary_entropy(estimate_by_id[node.node_id].probability_unavailable)
        for node in nodes
    ) / len(nodes)
    mean_confidence = sum(item.confidence for item in estimates) / len(estimates)
    direct_coverage = inside_count / len(nodes)
    mean_freshness = sum(freshness_values) / len(freshness_values)

    return {
        "step": step,
        "hoc": {
            "inside_fraction": round(direct_coverage, 4),
            "frontier_fraction": round(frontier_count / len(nodes), 4),
            "outside_fraction": round(outside_count / len(nodes), 4),
            "mean_freshness": round(mean_freshness, 4),
            "mean_confidence": round(mean_confidence, 4),
            "normalized_uncertainty": round(uncertainty, 4),
            "note": "Indicadores separados; não são condensados em um índice único.",
        },
        "zones": {
            "inside": inside_count,
            "frontier": frontier_count,
            "outside": outside_count,
            "outside_semantics": "sem evidência utilizável na janela; não significa dispositivo inexistente",
        },
        "cost": {
            "probes_generated_cumulative": min(generated_count, (step + 1) * len(nodes) * config.agent_count),
            "messages_received_cumulative": sum(
                item.received_step <= step
                for node_observations in observations_by_node.values()
                for item in node_observations
            ),
            "buffered_at_end_of_run": buffered_count,
            "dropped_from_agent_buffer_cumulative": dropped_count,
        },
    }


def _evaluation(
    config: SimulationConfig,
    nodes: list[Node],
    truth_by_step: list[dict[str, dict[str, bool]]],
    estimates_by_step: list[list[Estimate]],
    gap_events: list[CorrelatedEvent],
) -> dict[str, Any]:
    true_positive = false_positive = false_negative = true_negative = 0
    abstentions = 0
    total = config.steps * len(nodes)
    for step, estimates in enumerate(estimates_by_step):
        estimate_by_id = {item.node_id: item for item in estimates}
        for node in nodes:
            estimate = estimate_by_id[node.node_id]
            actual_unavailable = not truth_by_step[step][node.node_id]["reachable"]
            predicted_unavailable = estimate.reachability == Reachability.UNAVAILABLE
            if estimate.reachability == Reachability.UNKNOWN:
                abstentions += 1
            if actual_unavailable and predicted_unavailable:
                true_positive += 1
            elif not actual_unavailable and predicted_unavailable:
                false_positive += 1
            elif actual_unavailable and not predicted_unavailable:
                false_negative += 1
            else:
                true_negative += 1

    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2.0 * precision * recall / (precision + recall) if precision + recall else 0.0
    actual_online_count = true_negative + false_positive
    false_alarm_rate = false_positive / actual_online_count if actual_online_count else 0.0

    delay: int | None = None
    if config.scenario == "node-outage":
        target_node = nodes[0].node_id
        outage_end = config.fault_start + config.fault_duration
        first_detection = next(
            (
                step
                for step, estimates in enumerate(estimates_by_step)
                if config.fault_start <= step < outage_end
                if any(
                    item.node_id == target_node and item.reachability == Reachability.UNAVAILABLE
                    for item in estimates
                )
            ),
            None,
        )
        if first_detection is not None:
            delay = max(0, first_detection - config.fault_start)

    return {
        "unavailable_detection": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "false_alarm_rate": round(false_alarm_rate, 4),
            "unknown_rate": round(abstentions / total, 4),
            "classification_coverage": round((total - abstentions) / total, 4),
            "confusion_counts": {
                "true_positive": true_positive,
                "false_positive": false_positive,
                "false_negative_including_unknown": false_negative,
                "true_negative": true_negative,
            },
        },
        "node_outage_detection_delay_steps": delay,
        "correlated_event_candidates": len(gap_events),
        "evaluation_note": (
            "O estado-alvo é alcançabilidade ao mecanismo de observação. Um desconhecido conta como "
            "não detectado no recall; métricas descrevem apenas este cenário sintético."
        ),
    }


def run_experiment(config: SimulationConfig) -> dict[str, Any]:
    """Run one deterministic synthetic-network experiment and return its full trace."""
    config.validate()
    nodes, agents = _make_registry(config)
    observations, generated_count, dropped_count, buffered_count = _make_observations(
        config, nodes, agents
    )
    observations_by_node: dict[str, list[Observation]] = defaultdict(list)
    for observation in observations:
        observations_by_node[observation.node_id].append(observation)
    gap_events = _correlated_gap_events(observations, nodes, config)
    truth_by_step = [
        {
            node.node_id: _truth_for_node(config, node, step)
            for node in nodes
        }
        for step in range(config.steps)
    ]

    estimates_by_step: list[list[Estimate]] = []
    hoc_by_step: list[dict[str, Any]] = []
    for step in range(config.steps):
        step_estimates = [
            _estimate_node(
                node,
                step,
                observations_by_node.get(node.node_id, []),
                gap_events,
                config,
            )
            for node in nodes
        ]
        estimates_by_step.append(step_estimates)
        hoc_by_step.append(
            _hoc_metrics(
                step,
                nodes,
                step_estimates,
                observations_by_node,
                generated_count,
                dropped_count,
                buffered_count,
                config,
            )
        )

    final_estimates = estimates_by_step[-1]
    evaluation = _evaluation(config, nodes, truth_by_step, estimates_by_step, gap_events)
    return {
        "schema_version": "1.0",
        "config": config.to_dict(),
        "model_assumptions": {
            "packet_loss_is_known_to_estimator": True,
            "independent_evidence_unit": "one latest observation per agent and node",
            "correlated_gap_threshold": 0.75,
            "correlation_is_not_causality": True,
            "truth_is_evaluation_only": True,
        },
        "registry": {
            "nodes": [asdict(node) for node in nodes],
            "observer_agents": [asdict(agent) for agent in agents],
            "topology_note": "Nós são agrupados em regiões; enlaces individuais ainda não são modelados.",
        },
        "observations": [asdict(item) for item in observations],
        "ground_truth": [
            {"step": step, "nodes": truth}
            for step, truth in enumerate(truth_by_step)
        ],
        "estimates": [
            asdict(item) | {
                "reachability": item.reachability.value,
                "knowledge": item.knowledge.value,
                "horizon_zone": item.horizon_zone.value,
            }
            for step_estimates in estimates_by_step
            for item in step_estimates
        ],
        "horizon_metrics": hoc_by_step,
        "correlated_event_candidates": [asdict(event) for event in gap_events],
        "summary": {
            "final_horizon": hoc_by_step[-1]["hoc"],
            "final_estimates": [
                asdict(item) | {
                    "reachability": item.reachability.value,
                    "knowledge": item.knowledge.value,
                    "horizon_zone": item.horizon_zone.value,
                }
                for item in final_estimates
            ],
            "evaluation": evaluation,
        },
    }


def write_experiment(result: dict[str, Any], output_path: str) -> None:
    """Write a complete experiment artifact as UTF-8 JSON."""
    with open(output_path, "w", encoding="utf-8", newline="\n") as output_file:
        json.dump(result, output_file, ensure_ascii=False, indent=2)
        output_file.write("\n")
