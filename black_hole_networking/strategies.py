from __future__ import annotations

import math

from .models import Link, Node, Observation, ObserverAgent, SimulationConfig
from .inference import hmm_probability_unavailable
from .topology import Topology, shortest_path


def _entropy(probability: float) -> float:
    if probability <= 0.0 or probability >= 1.0:
        return 0.0
    return -probability * math.log2(probability) - (1.0 - probability) * math.log2(1.0 - probability)


def _posterior_for_node(
    node: Node,
    step: int,
    observations: list[Observation],
    config: SimulationConfig,
    failure_domains: dict[str, str],
) -> float:
    if config.estimator_mode == "hmm-temporal":
        return hmm_probability_unavailable(
            node, step, observations, config, failure_domains
        )
    latest_by_domain: dict[str, Observation] = {}
    for observation in observations:
        if observation.node_id != node.node_id or observation.received_step > step:
            continue
        if step - observation.observed_step > config.freshness_window_steps:
            continue
        domain = failure_domains.get(observation.agent_id, observation.agent_id)
        previous = latest_by_domain.get(domain)
        if (
            previous is None
            or observation.observed_step > previous.observed_step
            or (
                observation.observed_step == previous.observed_step
                and observation.responded
                and not previous.responded
            )
        ):
            latest_by_domain[domain] = observation
    evidence = list(latest_by_domain.values())
    if not evidence:
        return config.prior_unavailable

    prior = config.prior_unavailable
    log_odds = math.log(prior / (1.0 - prior))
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


def expected_information_gain(probability_unavailable: float, config: SimulationConfig) -> float:
    """Expected reduction of binary state entropy after one binary probe."""
    p_down = min(max(probability_unavailable, 1e-9), 1.0 - 1e-9)
    p_response_up = 1.0 - config.packet_loss
    p_response_down = config.assumed_response_if_unavailable
    p_response = p_down * p_response_down + (1.0 - p_down) * p_response_up
    p_no_response = 1.0 - p_response

    posterior_down_on_response = (p_down * p_response_down) / max(p_response, 1e-9)
    posterior_down_on_miss = (
        p_down * (1.0 - p_response_down) / max(p_no_response, 1e-9)
    )
    expected_after = (
        p_response * _entropy(posterior_down_on_response)
        + p_no_response * _entropy(posterior_down_on_miss)
    )
    return max(0.0, _entropy(p_down) - expected_after)


def effective_probe_budget(config: SimulationConfig, topology: Topology) -> int:
    requested = config.probe_budget_per_step
    if requested is None:
        requested = len(topology.nodes)
    return min(requested, len(topology.nodes) * len(topology.agents))


def select_probe_actions(
    config: SimulationConfig,
    topology: Topology,
    step: int,
    observations: list[Observation],
) -> list[dict[str, object]]:
    """Select a fixed-budget batch with periodic or expected-information policy."""
    nodes_by_id = {node.node_id: node for node in topology.nodes}
    agent_by_id = {agent.agent_id: agent for agent in topology.agents}
    pairs = [
        (agent.agent_id, node.node_id)
        for agent in topology.agents
        for node in topology.nodes
    ]
    failure_domains = {
        agent.agent_id: agent.failure_domain for agent in topology.agents
    }
    budget = effective_probe_budget(config, topology)

    if config.strategy == "periodic":
        start = (step * budget) % len(pairs)
        candidates = [pairs[(start + offset) % len(pairs)] for offset in range(len(pairs))]
        chosen = []
        spent = 0.0
        for agent_id, node_id in candidates:
            agent = agent_by_id[agent_id]
            path = shortest_path(topology, agent.attached_node, node_id) or ()
            path_cost = 1.0 + sum(
                link.cost for link in topology.links if link.link_id in path
            )
            if (
                config.probe_cost_budget_per_step is not None
                and spent + path_cost > config.probe_cost_budget_per_step
            ):
                continue
            chosen.append((agent_id, node_id))
            spent += path_cost
            if len(chosen) >= budget:
                break
    else:
        scores: list[tuple[float, str, str, tuple[str, ...], float]] = []
        for agent_id, node_id in pairs:
            agent = agent_by_id[agent_id]
            node = nodes_by_id[node_id]
            path = shortest_path(topology, agent.attached_node, node_id)
            planned_path = path or ()
            link_costs = {link.link_id: link.cost for link in topology.links}
            cost = 1.0 + sum(link_costs[link_id] for link_id in planned_path)
            belief = _posterior_for_node(
                node, step - 1, observations, config, failure_domains
            )
            gain = expected_information_gain(belief, config)
            utility = gain * (0.5 + node.criticality) / cost
            scores.append((utility, agent_id, node_id, planned_path, cost))
        chosen = []
        spent = 0.0
        chosen_domain_targets: set[tuple[str, str]] = set()
        for _, agent_id, node_id, _, cost in sorted(
            scores, key=lambda item: (-item[0], item[1], item[2])
        ):
            domain_target = (failure_domains[agent_id], node_id)
            if config.strategy == "adaptive-dependency" and domain_target in chosen_domain_targets:
                continue
            if (
                config.probe_cost_budget_per_step is not None
                and spent + cost > config.probe_cost_budget_per_step
            ):
                continue
            chosen.append((agent_id, node_id))
            spent += cost
            chosen_domain_targets.add(domain_target)
            if len(chosen) >= budget:
                break

    output: list[dict[str, object]] = []
    link_costs = {link.link_id: link.cost for link in topology.links}
    for index, (agent_id, node_id) in enumerate(chosen):
        agent = agent_by_id[agent_id]
        path = shortest_path(topology, agent.attached_node, node_id) or ()
        output.append(
            {
                "action_id": f"probe:{step:04d}:{index:04d}",
                "selected_step": step,
                "agent_id": agent_id,
                "node_id": node_id,
                "planned_path": list(path),
                "cost": round(1.0 + sum(link_costs[link_id] for link_id in path), 4),
                "strategy": config.strategy,
            }
        )
    return output
