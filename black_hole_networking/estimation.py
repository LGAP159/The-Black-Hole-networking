from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from .models import (
    CorrelatedEvent,
    Estimate,
    HorizonZone,
    KnowledgeState,
    Node,
    Observation,
    Reachability,
    SimulationConfig,
)


def correlated_gap_events(
    observations: list[Observation],
    actions: list[dict[str, object]],
    nodes: list[Node],
) -> list[CorrelatedEvent]:
    node_by_id = {node.node_id: node for node in nodes}
    expected: dict[tuple[str, int], int] = defaultdict(int)
    observed: dict[tuple[str, int], list[Observation]] = defaultdict(list)
    for action in actions:
        node = node_by_id[str(action["node_id"])]
        expected[(node.region, int(action["selected_step"]))] += 1
    for observation in observations:
        region = node_by_id[observation.node_id].region
        observed[(region, observation.observed_step)].append(observation)

    regions = sorted({node.region for node in nodes})
    candidates: list[CorrelatedEvent] = []
    for region in regions:
        for step in sorted({key[1] for key in expected if key[0] == region}):
            expected_count = expected[(region, step)]
            rows = observed.get((region, step), [])
            if expected_count == 0 or len(rows) < math.ceil(expected_count * 0.60):
                continue
            miss_fraction = sum(not row.responded for row in rows) / len(rows)
            other_rows = [
                row
                for other_region in regions
                if other_region != region
                for row in observed.get((other_region, step), [])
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


def posterior_unavailable(evidence: list[Observation], config: SimulationConfig) -> float:
    if not evidence:
        return 0.5
    log_odds = math.log(config.prior_unavailable / (1.0 - config.prior_unavailable))
    epsilon = 1e-9
    p_response_online = min(max(1.0 - config.packet_loss, epsilon), 1.0 - epsilon)
    p_no_response_online = 1.0 - p_response_online
    p_response_unavailable = config.assumed_response_if_unavailable
    p_no_response_unavailable = 1.0 - p_response_unavailable
    for observation in evidence:
        if observation.responded:
            ratio = max(p_response_unavailable, epsilon) / p_response_online
        else:
            ratio = p_no_response_unavailable / max(p_no_response_online, epsilon)
        log_odds += math.log(max(ratio, epsilon))
    if log_odds >= 40:
        return 1.0
    if log_odds <= -40:
        return 0.0
    return 1.0 / (1.0 + math.exp(-log_odds))


def estimate_node(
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
        if observation.received_step <= step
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
    current_evidence = [item for item in evidence if item.observed_step == step]
    last_observation_step = max((item.observed_step for item in evidence), default=None)
    evidence_ids = tuple(sorted(item.observation_id for item in evidence))
    current_gap = (node.region, step) in active_gaps
    probability_unavailable = (
        0.5 if current_gap or not current_evidence else posterior_unavailable(evidence, config)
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
        independent_misses = sum(not item.responded for item in evidence)
        if (
            current_evidence
            and independent_misses >= config.minimum_independent_agents
            and probability_unavailable >= config.inference_threshold
        ):
            reachability = Reachability.UNAVAILABLE
            knowledge = KnowledgeState.INFERRED
            confidence = probability_unavailable
        else:
            reachability = Reachability.UNKNOWN
            knowledge = KnowledgeState.UNKNOWN
            confidence = 0.5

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


def binary_entropy(probability: float) -> float:
    if probability <= 0.0 or probability >= 1.0:
        return 0.0
    return -probability * math.log2(probability) - (1.0 - probability) * math.log2(1.0 - probability)


def hoc_metrics(
    step: int,
    nodes: list[Node],
    estimates: list[Estimate],
    observations_by_node: dict[str, list[Observation]],
    actions: list[dict[str, object]],
    dropped_count: int,
    buffered_count: int,
    config: SimulationConfig,
) -> dict[str, Any]:
    estimate_by_id = {item.node_id: item for item in estimates}
    inside = sum(item.horizon_zone == HorizonZone.INSIDE for item in estimates)
    frontier = sum(item.horizon_zone == HorizonZone.FRONTIER for item in estimates)
    outside = sum(item.horizon_zone == HorizonZone.OUTSIDE for item in estimates)
    freshness_values: list[float] = []
    for node in nodes:
        positives = [
            item
            for item in observations_by_node.get(node.node_id, [])
            if item.responded and item.received_step <= step
        ]
        latest = max(positives, key=lambda item: item.observed_step, default=None)
        age = None if latest is None else max(0, step - latest.observed_step)
        freshness_values.append(
            0.0 if age is None else max(0.0, 1.0 - age / (config.freshness_window_steps + 1))
        )
    uncertainty = sum(binary_entropy(item.probability_unavailable) for item in estimates) / len(nodes)
    mean_confidence = sum(item.confidence for item in estimates) / len(nodes)
    scheduled = [action for action in actions if int(action["selected_step"]) <= step]
    return {
        "step": step,
        "hoc": {
            "inside_fraction": round(inside / len(nodes), 4),
            "frontier_fraction": round(frontier / len(nodes), 4),
            "outside_fraction": round(outside / len(nodes), 4),
            "mean_freshness": round(sum(freshness_values) / len(nodes), 4),
            "mean_confidence": round(mean_confidence, 4),
            "normalized_uncertainty": round(uncertainty, 4),
            "note": "Indicadores separados; não são condensados em um índice único.",
        },
        "zones": {
            "inside": inside,
            "frontier": frontier,
            "outside": outside,
            "outside_semantics": "sem evidência utilizável na janela; não significa dispositivo inexistente",
        },
        "cost": {
            "probes_scheduled_cumulative": len(scheduled),
            "probe_path_cost_cumulative": round(sum(float(item["cost"]) for item in scheduled), 4),
            "messages_received_cumulative": sum(
                item.received_step <= step
                for node_observations in observations_by_node.values()
                for item in node_observations
            ),
            "buffered_at_end_of_run": buffered_count,
            "dropped_from_agent_buffer_cumulative": dropped_count,
        },
    }


def evaluate_run(
    config: SimulationConfig,
    nodes: list[Node],
    truth_by_step: list[dict[str, dict[str, Any]]],
    estimates_by_step: list[list[Estimate]],
    diagnoses: list[dict[str, Any]],
    gap_events: list[CorrelatedEvent],
) -> dict[str, Any]:
    tp = fp = fn = tn = unknown_count = 0
    total = config.steps * len(nodes)
    for step, estimates in enumerate(estimates_by_step):
        by_id = {item.node_id: item for item in estimates}
        for node in nodes:
            estimate = by_id[node.node_id]
            actual_down = not truth_by_step[step]["nodes"][node.node_id]["reachable_to_core"]
            predicted_down = estimate.reachability == Reachability.UNAVAILABLE
            unknown_count += estimate.reachability == Reachability.UNKNOWN
            if actual_down and predicted_down:
                tp += 1
            elif not actual_down and predicted_down:
                fp += 1
            elif actual_down:
                fn += 1
            else:
                tn += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    false_alarm = fp / (fp + tn) if fp + tn else 0.0

    expected_scope: str | None = None
    expected_target: str | None = None
    if config.scenario == "node-outage":
        expected_scope, expected_target = "node", "node-000"
    elif config.scenario == "correlated-outage":
        expected_scope, expected_target = "region", "region-00"
    elif config.scenario in {"link-outage", "region-partition"}:
        expected_scope, expected_target = "link", "backbone:region-00:region-01"
    elif config.scenario == "agent-outage":
        expected_scope, expected_target = "agent", "agent-00"
    active_steps = range(
        config.fault_start,
        min(config.steps, config.fault_start + config.fault_duration),
    )
    diagnosis_hits = 0
    diagnosis_top3_hits = 0
    expected_posterior_total = 0.0
    diagnosis_total = 0
    if expected_scope is not None:
        for step in active_steps:
            if step >= len(diagnoses):
                continue
            ranked = diagnoses[step]["top_hypotheses"]
            diagnosis_total += 1
            matching_rank = next(
                (
                    index
                    for index, item in enumerate(ranked)
                    if item["scope"] == expected_scope and item["target"] == expected_target
                ),
                None,
            )
            diagnosis_hits += matching_rank == 0
            diagnosis_top3_hits += matching_rank is not None and matching_rank < 3
            expected_posterior_total += (
                float(ranked[matching_rank]["posterior"]) if matching_rank is not None else 0.0
            )

    detection_delay: int | None = None
    if config.scenario == "node-outage":
        for step in active_steps:
            if any(
                item.node_id == "node-000" and item.reachability == Reachability.UNAVAILABLE
                for item in estimates_by_step[step]
            ):
                detection_delay = step - config.fault_start
                break

    return {
        "unavailable_detection": {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "false_alarm_rate": round(false_alarm, 4),
            "unknown_rate": round(unknown_count / total, 4),
            "classification_coverage": round((total - unknown_count) / total, 4),
            "confusion_counts": {
                "true_positive": tp,
                "false_positive": fp,
                "false_negative_including_unknown": fn,
                "true_negative": tn,
            },
        },
        "diagnosis_top1_accuracy_during_injected_fault": (
            round(diagnosis_hits / diagnosis_total, 4) if diagnosis_total else None
        ),
        "diagnosis_top3_accuracy_during_injected_fault": (
            round(diagnosis_top3_hits / diagnosis_total, 4) if diagnosis_total else None
        ),
        "mean_posterior_on_injected_hypothesis": (
            round(expected_posterior_total / diagnosis_total, 4) if diagnosis_total else None
        ),
        "node_outage_detection_delay_steps": detection_delay,
        "correlated_event_candidates": len(gap_events),
        "evaluation_note": (
            "A referência compara alcançabilidade ao núcleo. Estados desconhecidos contam como não detectados "
            "no recall; o ranking de diagnóstico assume uma falha dominante e não prova causa."
        ),
    }
