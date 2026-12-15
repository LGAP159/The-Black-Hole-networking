from __future__ import annotations

import hashlib
import ast
import inspect
import json
import random
from collections import defaultdict
from dataclasses import asdict, replace
from typing import Any

from .diagnosis import diagnose_step
from .clock import SimulationClock
from .estimation import correlated_gap_events, estimate_node, evaluate_run, hoc_metrics
from .models import HeartbeatObservation, Observation, SimulationConfig
from .provenance import build_provenance
from .strategies import effective_probe_budget, select_probe_actions
from .topology import Topology, active_link_ids, build_topology, reachable_from_core, service_available, shortest_path


def _random_for(seed: int, *parts: object) -> random.Random:
    material = "|".join(str(item) for item in (seed, *parts)).encode("utf-8")
    value = int.from_bytes(hashlib.blake2b(material, digest_size=8).digest(), "big")
    return random.Random(value)


def _agent_active(config: SimulationConfig, agent_id: str, step: int) -> bool:
    if config.scenario not in {"agent-outage", "multi-fault"}:
        return True
    return not (
        agent_id == "agent-00"
        and config.fault_start <= step < config.fault_start + config.fault_duration
    )


def _path_map(topology: Topology) -> dict[str, tuple[str, ...]]:
    return {
        agent.agent_id: shortest_path(topology, agent.attached_node, topology.core_node_id) or ()
        for agent in topology.agents
    }


def _serialize_estimate(item: Any) -> dict[str, Any]:
    result = asdict(item)
    result["reachability"] = item.reachability.value
    result["knowledge"] = item.knowledge.value
    result["horizon_zone"] = item.horizon_zone.value
    return result


def _check_strict_invariants(result: dict[str, Any], config: SimulationConfig) -> None:
    from .diagnosis import diagnose_step
    from .estimation import correlated_gap_events, estimate_node
    from .strategies import select_probe_actions

    for component in (estimate_node, correlated_gap_events, diagnose_step, select_probe_actions):
        if "ground_truth" in inspect.signature(component).parameters:
            raise AssertionError(f"{component.__name__} não pode receber ground_truth")
        tree = ast.parse(inspect.getsource(component))
        forbidden_names = {"ground_truth", "truth_by_step"}
        leaked_names = {
            identifier
            for node in ast.walk(tree)
            for identifier in (
                [node.id] if isinstance(node, ast.Name)
                else [node.attr] if isinstance(node, ast.Attribute)
                else [node.value] if isinstance(node, ast.Constant) and isinstance(node.value, str)
                else []
            )
            if identifier in forbidden_names
        }
        if leaked_names:
            raise AssertionError(
                f"{component.__name__} acessa campos exclusivos de avaliação: {sorted(leaked_names)}"
            )

    budget = int(result["summary"]["probe_budget_per_step"])
    actions = result["probe_schedule"]
    costs_by_step: dict[int, float] = defaultdict(float)
    counts_by_step: dict[int, int] = defaultdict(int)
    for action in actions:
        step = int(action["selected_step"])
        cost = float(action["cost"])
        if cost < 0:
            raise AssertionError("custo de sondagem não pode ser negativo")
        costs_by_step[step] += cost
        counts_by_step[step] += 1
    if any(count > budget for count in counts_by_step.values()):
        raise AssertionError("orçamento de sondagens excedido")
    if config.probe_cost_budget_per_step is not None and any(
        spent > config.probe_cost_budget_per_step + 1e-8
        for spent in costs_by_step.values()
    ):
        raise AssertionError("orçamento de custo por passo excedido")

    for metric in result["horizon_metrics"]:
        step = int(metric["step"])
        zones = metric["zones"]
        if zones["inside"] + zones["frontier"] + zones["outside"] != config.node_count:
            raise AssertionError(f"contagem HOC inválida no passo {step}")
        expected_cost = sum(cost for action_step, cost in costs_by_step.items() if action_step <= step)
        actual_cost = metric["cost"]["probe_path_cost_cumulative"]
        if abs(expected_cost - actual_cost) > 1e-8:
            raise AssertionError(f"custo acumulado inconsistente no passo {step}")


def run_experiment(config: SimulationConfig) -> dict[str, Any]:
    """Run a deterministic graph-based experiment and return a replayable artifact."""
    config.validate()
    topology = build_topology(config)
    nodes = list(topology.nodes)
    agents = list(topology.agents)
    node_by_id = {node.node_id: node for node in nodes}
    failure_domains = {
        agent.agent_id: agent.failure_domain for agent in agents
    }
    agent_core_paths = _path_map(topology)
    selected_actions: list[dict[str, object]] = []
    observations: list[Observation] = []
    heartbeats: list[HeartbeatObservation] = []
    pending: dict[str, list[tuple[Observation, int]]] = {
        agent.agent_id: [] for agent in agents
    }
    dropped_from_buffer = 0
    buffered_history: list[int] = []
    truth_by_step: list[dict[str, Any]] = []

    clock = SimulationClock()
    for _ in range(config.steps):
        step = clock.now
        enabled_links = active_link_ids(config, topology, step)
        core_component = reachable_from_core(topology, enabled_links)
        step_truth = {
            "step": step,
            "links": {link.link_id: link.link_id in enabled_links for link in topology.links},
            "nodes": {
                node.node_id: {
                    "service_available": service_available(config, node, step),
                    "reachable_to_core": (
                        node.node_id in core_component and service_available(config, node, step)
                    ),
                }
                for node in nodes
            },
            "agents": {
                agent.agent_id: {
                    "agent_available": _agent_active(config, agent.agent_id, step),
                    "uplink_available": (
                        _agent_active(config, agent.agent_id, step)
                        and shortest_path(
                            topology,
                            agent.attached_node,
                            topology.core_node_id,
                            enabled_links,
                        ) is not None
                    ),
                }
                for agent in agents
            },
        }
        truth_by_step.append(step_truth)

        actions = select_probe_actions(config, topology, step, observations)
        selected_actions.extend(actions)
        actions_by_agent: dict[str, list[dict[str, object]]] = defaultdict(list)
        for action in actions:
            actions_by_agent[str(action["agent_id"])].append(action)

        for agent in agents:
            agent_is_active = _agent_active(config, agent.agent_id, step)
            active_core_path = shortest_path(
                topology,
                agent.attached_node,
                topology.core_node_id,
                enabled_links,
            )
            heartbeat_received = (
                agent_is_active
                and active_core_path is not None
                and _random_for(config.seed, "heartbeat", agent.agent_id, step).random()
                >= config.core_link_loss
            )
            heartbeats.append(
                HeartbeatObservation(
                    heartbeat_id=f"heartbeat:{agent.agent_id}:{step:04d}",
                    agent_id=agent.agent_id,
                    observed_step=step,
                    received=heartbeat_received,
                )
            )

            queue = pending[agent.agent_id]
            if agent_is_active:
                for action in actions_by_agent.get(agent.agent_id, []):
                    node = node_by_id[str(action["node_id"])]
                    planned_path = tuple(str(link_id) for link_id in action["planned_path"])
                    active_target_path = shortest_path(
                        topology,
                        agent.attached_node,
                        node.node_id,
                        enabled_links,
                    )
                    responded = (
                        service_available(config, node, step)
                        and active_target_path is not None
                        and _random_for(
                            config.seed,
                            "probe-response",
                            agent.agent_id,
                            node.node_id,
                            step,
                        ).random()
                        >= config.packet_loss
                    )
                    observation = Observation(
                        observation_id=f"{agent.agent_id}:{node.node_id}:{step:04d}",
                        node_id=node.node_id,
                        agent_id=agent.agent_id,
                        observed_step=step,
                        received_step=-1,
                        responded=responded,
                        path_links=planned_path,
                    )
                    delay_steps = _random_for(
                        config.seed,
                        "message-delay",
                        agent.agent_id,
                        node.node_id,
                        step,
                    ).randint(0, config.max_delay_steps)
                    ready_step = clock.after(delay_steps)
                    if len(queue) >= config.max_buffered_observations:
                        queue.pop(0)
                        dropped_from_buffer += 1
                    queue.append((observation, ready_step))

            data_path_available = (
                agent_is_active
                and active_core_path is not None
                and _random_for(config.seed, "data-uplink", agent.agent_id, step).random()
                >= config.core_link_loss
            )
            if data_path_available:
                retained: list[tuple[Observation, int]] = []
                for observation, ready_step in queue:
                    if ready_step <= step:
                        observations.append(
                            replace(observation, received_step=step)
                        )
                    else:
                        retained.append((observation, ready_step))
                pending[agent.agent_id] = retained
        buffered_history.append(sum(len(queue) for queue in pending.values()))
        clock.advance()

    observations.sort(
        key=lambda item: (item.received_step, item.observed_step, item.agent_id, item.node_id)
    )
    observations_by_node: dict[str, list[Observation]] = defaultdict(list)
    for observation in observations:
        observations_by_node[observation.node_id].append(observation)
    gap_events = correlated_gap_events(observations, selected_actions, nodes)

    estimates_by_step: list[list[Any]] = []
    hoc_by_step: list[dict[str, Any]] = []
    diagnoses: list[dict[str, Any]] = []
    for step in range(config.steps):
        step_estimates = [
            estimate_node(
                node,
                step,
                observations_by_node.get(node.node_id, []),
                gap_events,
                config,
                failure_domains,
            )
            for node in nodes
        ]
        estimates_by_step.append(step_estimates)
        hoc_by_step.append(
            hoc_metrics(
                step,
                nodes,
                step_estimates,
                observations_by_node,
                selected_actions,
                dropped_from_buffer,
                buffered_history[step],
                config,
            )
        )
        diagnoses.append(
            diagnose_step(
                step,
                observations,
                heartbeats,
                selected_actions,
                topology,
                agent_core_paths,
                config,
            )
        )

    evaluation = evaluate_run(
        config,
        nodes,
        truth_by_step,
        estimates_by_step,
        diagnoses,
        gap_events,
    )
    estimate_rows = [
        _serialize_estimate(item)
        for step_estimates in estimates_by_step
        for item in step_estimates
    ]
    timeline: list[dict[str, Any]] = []
    for step in range(config.steps):
        timeline.append(
            {
                "step": step,
                "topology_state": truth_by_step[step]["links"],
                "probe_actions": [
                    item for item in selected_actions if item["selected_step"] == step
                ],
                "observations_received": [
                    asdict(item) for item in observations if item.received_step == step
                ],
                "heartbeat_checks": [
                    asdict(item) for item in heartbeats if item.observed_step == step
                ],
                "estimates": [
                    _serialize_estimate(item) for item in estimates_by_step[step]
                ],
                "hoc": hoc_by_step[step]["hoc"],
                "diagnosis": diagnoses[step],
            }
        )

    result = {
        "schema_version": "2.1",
        "config": config.to_dict(),
        "model_assumptions": {
            "truth_is_evaluation_only": True,
            "independent_evidence_unit": (
                "latest observation per failure domain and node within the freshness window"
            ),
            "probe_loss_assumption": config.packet_loss,
            "single_fault_diagnosis": True,
            "diagnosis_is_causal_proof": False,
            "adaptive_objective": "expected binary entropy reduction divided by path cost",
        },
        "topology": {
            "nodes": [asdict(node) for node in nodes],
            "links": [asdict(link) for link in topology.links],
            "observer_agents": [asdict(agent) for agent in agents],
            "core_node_id": topology.core_node_id,
            "region_gateways": topology.region_gateways,
            "agent_core_paths": {
                agent_id: list(path) for agent_id, path in agent_core_paths.items()
            },
        },
        "probe_schedule": selected_actions,
        "observations": [asdict(item) for item in observations],
        "heartbeats": [asdict(item) for item in heartbeats],
        "ground_truth": truth_by_step,
        "estimates": estimate_rows,
        "horizon_metrics": hoc_by_step,
        "diagnoses": diagnoses,
        "correlated_event_candidates": [asdict(event) for event in gap_events],
        "timeline": timeline,
        "summary": {
            "strategy": config.strategy,
            "probe_budget_per_step": effective_probe_budget(config, topology),
            "final_horizon": hoc_by_step[-1]["hoc"],
            "final_estimates": [
                _serialize_estimate(item) for item in estimates_by_step[-1]
            ],
            "final_diagnosis": diagnoses[-1],
            "evaluation": evaluation,
        },
    }
    result["provenance"] = build_provenance(config.to_dict(), result)
    if config.strict_invariants:
        _check_strict_invariants(result, config)
    return result


def write_experiment(result: dict[str, Any], output_path: str) -> None:
    """Write a complete experiment artifact as UTF-8 JSON."""
    with open(output_path, "w", encoding="utf-8", newline="\n") as output_file:
        json.dump(result, output_file, ensure_ascii=False, indent=2)
        output_file.write("\n")
