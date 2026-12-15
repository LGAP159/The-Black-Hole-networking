from __future__ import annotations

import math

from .models import CorrelatedEvent, Node, Observation, SimulationConfig


def hmm_probability_unavailable(
    node: Node,
    step: int,
    observations: list[Observation],
    config: SimulationConfig,
    failure_domains: dict[str, str],
    gap_events: list[CorrelatedEvent] | None = None,
) -> float:
    """Forward-filter a binary availability HMM, replaying late evidence at its observed step."""
    gaps = {
        (event.region, event.observed_step)
        for event in (gap_events or [])
        if event.detected_step <= step
    }
    probability_down = config.prior_unavailable
    epsilon = 1e-9
    for current_step in range(step + 1):
        if current_step:
            probability_down = (
                probability_down * (1.0 - config.hmm_recovery_probability)
                + (1.0 - probability_down) * config.hmm_failure_probability
            )
        if (node.region, current_step) in gaps:
            continue
        latest_by_domain: dict[str, Observation] = {}
        for observation in observations:
            if (
                observation.node_id != node.node_id
                or observation.observed_step != current_step
                or observation.received_step > step
            ):
                continue
            domain = failure_domains.get(observation.agent_id, observation.agent_id)
            previous = latest_by_domain.get(domain)
            if previous is None or (observation.responded and not previous.responded):
                latest_by_domain[domain] = observation
        for observation in latest_by_domain.values():
            response_online = min(max(1.0 - config.packet_loss, epsilon), 1.0 - epsilon)
            response_down = config.assumed_response_if_unavailable
            likelihood_down = response_down if observation.responded else 1.0 - response_down
            likelihood_up = response_online if observation.responded else 1.0 - response_online
            numerator = probability_down * likelihood_down
            denominator = numerator + (1.0 - probability_down) * likelihood_up
            probability_down = numerator / max(denominator, epsilon)
    return min(max(probability_down, 0.0), 1.0)
