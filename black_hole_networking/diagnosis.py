from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from .models import HeartbeatObservation, Node, Observation, ObserverAgent, SimulationConfig
from .topology import Topology, shortest_path


def _log_bernoulli(value: bool, probability_true: float) -> float:
    probability_true = min(max(probability_true, 1e-9), 1.0 - 1e-9)
    return math.log(probability_true if value else 1.0 - probability_true)


def diagnose_step(
    step: int,
    observations: list[Observation],
    heartbeats: list[HeartbeatObservation],
    actions: list[dict[str, object]],
    topology: Topology,
    agent_core_paths: dict[str, tuple[str, ...]],
    config: SimulationConfig,
) -> dict[str, Any]:
    """Rank simple fault hypotheses from probe outcomes and heartbeat timeouts."""
    nodes_by_id = {node.node_id: node for node in topology.nodes}
    hypotheses: list[tuple[str, str, str]] = [("healthy", "network", "Nenhuma falha específica")]
    hypotheses.extend(("node", node.node_id, f"Indisponibilidade do nó {node.node_id}") for node in topology.nodes)
    regions = sorted({node.region for node in topology.nodes})
    hypotheses.extend(("region", region, f"Falha de serviço compartilhada em {region}") for region in regions)
    hypotheses.extend(("link", link.link_id, f"Falha no enlace {link.link_id}") for link in topology.links)
    hypotheses.extend(("agent", agent.agent_id, f"Agente ou enlace de retorno de {agent.agent_id}") for agent in topology.agents)

    # Include observations delivered now, even when the probe was made earlier.
    # Their original step remains part of the key so they cannot be mistaken for
    # the result of a new probe to the same node by the same agent.
    current_observations = [
        item for item in observations
        if item.received_step == step
        and item.observed_step <= step
        and step - item.observed_step <= config.freshness_window_steps
    ]
    current_heartbeats = [item for item in heartbeats if item.observed_step == step]
    observation_by_action = {
        (item.agent_id, item.node_id, item.observed_step): item
        for item in current_observations
    }
    heartbeat_by_agent = {item.agent_id: item for item in current_heartbeats}
    actions_by_agent: dict[str, list[dict[str, object]]] = defaultdict(list)
    arriving_action_keys = set(observation_by_action)
    for action in actions:
        action_key = (
            str(action["agent_id"]),
            str(action["node_id"]),
            int(action["selected_step"]),
        )
        if action["selected_step"] == step or action_key in arriving_action_keys:
            actions_by_agent[str(action["agent_id"])].append(action)

    p_response_healthy = max(1e-6, 1.0 - config.packet_loss)
    p_response_fault = config.assumed_response_if_unavailable
    p_message_received = max(
        1e-6,
        (1.0 - config.core_link_loss) / (config.max_delay_steps + 1),
    )
    p_heartbeat_received = max(1e-6, 1.0 - config.core_link_loss)
    log_priors: dict[tuple[str, str], float] = {}
    fault_count = len(hypotheses) - 1
    for kind, target, _ in hypotheses:
        prior = 0.80 if kind == "healthy" else 0.20 / max(1, fault_count)
        log_priors[(kind, target)] = math.log(prior)

    log_scores: list[tuple[float, tuple[str, str, str]]] = []
    for kind, target, _ in hypotheses:
        score = log_priors[(kind, target)]
        for action in actions_by_agent.values():
            for planned in action:
                pair = (str(planned["agent_id"]), str(planned["node_id"]))
                action_step = int(planned["selected_step"])
                result = observation_by_action.get((*pair, action_step))
                result_received = result is not None
                agent_id, node_id = pair
                evidence_weight = max(
                    0.0,
                    1.0 - (step - action_step) / (config.freshness_window_steps + 1),
                )

                downlink_affected = (
                    (kind == "agent" and agent_id == target)
                    or (
                        kind == "link"
                        and target in agent_core_paths.get(agent_id, ())
                    )
                )
                result_probability = 0.01 if downlink_affected else p_message_received
                score += evidence_weight * _log_bernoulli(result_received, result_probability)

                if result is not None:
                    target_failure = (
                        (kind == "node" and node_id == target)
                        or (
                            kind == "region"
                            and nodes_by_id[node_id].region == target
                        )
                        or (kind == "link" and target in result.path_links)
                    )
                    if kind == "agent" and agent_id == target:
                        target_failure = True
                    response_probability = p_response_fault if target_failure else p_response_healthy
                    score += evidence_weight * _log_bernoulli(result.responded, response_probability)

        for agent in topology.agents:
            heartbeat = heartbeat_by_agent.get(agent.agent_id)
            if heartbeat is None:
                continue
            affected = (
                (kind == "agent" and agent.agent_id == target)
                or (
                    kind == "link"
                    and target in agent_core_paths.get(agent.agent_id, ())
                )
            )
            heartbeat_probability = 0.01 if affected else p_heartbeat_received
            score += _log_bernoulli(heartbeat.received, heartbeat_probability)
        log_scores.append((score, (kind, target, _)))

    max_score = max(score for score, _ in log_scores)
    weights = [(math.exp(score - max_score), hypothesis) for score, hypothesis in log_scores]
    denominator = sum(weight for weight, _ in weights)
    ranked = sorted(
        (
            {
                "hypothesis": description,
                "scope": kind,
                "target": target,
                "posterior": round(weight / denominator, 6),
            }
            for weight, (kind, target, description) in weights
        ),
        key=lambda item: item["posterior"],
        reverse=True,
    )
    return {
        "step": step,
        "top_hypotheses": ranked[:5],
        "model": "Bayes simples sobre falhas únicas candidatas",
        "note": (
            "Posteriores dependem das probabilidades configuradas e da hipótese de uma falha dominante. "
            "O ranking não prova causalidade e pode não identificar falhas simultâneas."
        ),
    }
