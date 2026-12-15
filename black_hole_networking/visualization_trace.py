from __future__ import annotations

import math
import hashlib
import json
from typing import Any


def _binary_entropy(probability: float) -> float:
    if probability <= 0.0 or probability >= 1.0:
        return 0.0
    return -probability * math.log2(probability) - (1.0 - probability) * math.log2(1.0 - probability)


def build_visualization_trace(experiment: dict[str, Any]) -> dict[str, Any]:
    """Project a simulation artifact into a stable, render-only replay contract."""
    config = experiment["config"]
    topology = experiment["topology"]
    nodes = topology["nodes"]
    links = topology["links"]
    agents = topology["observer_agents"]
    link_by_id = {link["link_id"]: link for link in links}
    agent_by_id = {agent["agent_id"]: agent for agent in agents}
    observations_by_action = {
        (item["agent_id"], item["node_id"], item["observed_step"]): item
        for item in experiment["observations"]
    }

    topology_nodes = []
    gateway_ids = set(topology["region_gateways"].values())
    for node in nodes:
        topology_nodes.append(
            {
                "id": node["node_id"],
                "role": (
                    "core" if node["node_id"] == topology["core_node_id"]
                    else "gateway" if node["node_id"] in gateway_ids
                    else "node"
                ),
                "region": node["region"],
                "criticality": node["criticality"],
            }
        )

    projected_steps = []
    for frame in experiment["timeline"]:
        step = frame["step"]
        truth = experiment["ground_truth"][step]
        diagnosis = frame["diagnosis"]
        estimates_by_id = {item["node_id"]: item for item in frame["estimates"]}
        frame_nodes = []
        for node in nodes:
            estimate = estimates_by_id[node["node_id"]]
            p_down = estimate["probability_unavailable"]
            frame_nodes.append(
                {
                    "id": node["node_id"],
                    "hoc_zone": estimate["horizon_zone"],
                    "epistemic_state": estimate["knowledge"],
                    "estimated_unavailability_prob": p_down,
                    "uncertainty_entropy": round(_binary_entropy(p_down), 6),
                    "confidence": estimate["confidence"],
                    "last_observation_step": estimate["last_observation_step"],
                    "justification": {
                        "summary": (
                            f"{estimate['knowledge']} / {estimate['reachability']}; "
                            f"última evidência no passo {estimate['last_observation_step']}"
                        ),
                        "used_evidence_ids": estimate["evidence_ids"],
                        "discarded_evidence_ids": [],
                        "top_hypotheses": diagnosis["top_hypotheses"],
                    },
                    "ground_truth": {
                        "service_available": truth["nodes"][node["node_id"]]["service_available"],
                        "reachable_to_core": truth["nodes"][node["node_id"]]["reachable_to_core"],
                    },
                }
            )

        probe_events = []
        for action in frame["probe_actions"]:
            agent = agent_by_id[action["agent_id"]]
            route_nodes = [agent["attached_node"]]
            current = agent["attached_node"]
            for link_id in action["planned_path"]:
                link = link_by_id[link_id]
                current = link["target"] if link["source"] == current else link["source"]
                route_nodes.append(current)
            observation = observations_by_action.get(
                (action["agent_id"], action["node_id"], step)
            )
            if observation is None:
                status = "not_observed"
            elif observation["received_step"] > step:
                status = "delayed"
            else:
                status = "delivered"
            probe_events.append(
                {
                    "probe_id": action["action_id"],
                    "agent_id": action["agent_id"],
                    "target_node_id": action["node_id"],
                    "route_node_ids": route_nodes,
                    "route_link_ids": action["planned_path"],
                    "status": status,
                    "responded": observation["responded"] if observation else None,
                    "observed_step": observation["observed_step"] if observation else None,
                    "received_step": observation["received_step"] if observation else None,
                    "probe_step": step,
                    "observation_time": observation["observed_step"] if observation else step,
                    "core_ingest_time": observation["received_step"] if observation else None,
                }
            )

        projected_steps.append(
            {
                "step": step,
                "clocks": {
                    "probe_step": step,
                    "observation_time": step,
                    "core_ingest_time": step,
                },
                "hoc_metrics": {
                    "direct_coverage": frame["hoc"]["inside_fraction"],
                    "freshness": frame["hoc"]["mean_freshness"],
                    "mean_confidence": frame["hoc"]["mean_confidence"],
                    "normalized_uncertainty": frame["hoc"]["normalized_uncertainty"],
                    "perception_delay_steps": frame["hoc"]["perception_delay_steps"],
                },
                "probe_count": len(frame["probe_actions"]),
                "probe_cost": round(
                    sum(float(action.get("cost", 0.0)) for action in frame["probe_actions"]),
                    6,
                ),
                "nodes": frame_nodes,
                "links": [
                    {
                        "id": link["link_id"],
                        "state": "unknown",
                        "ground_truth_state": (
                            "up" if frame["topology_state"][link["link_id"]] else "down"
                        ),
                    }
                    for link in links
                ],
                "probes_and_observations": probe_events,
                "events_received": frame["observations_received"],
                "heartbeat_checks": frame["heartbeat_checks"],
                "diagnosis": diagnosis,
            }
        )

    trace = {
        "schema_version": "1.0.0",
        "experiment": {
            "id": f"{config['scenario']}-{config['strategy']}-s{config['seed']}",
            "scenario": config["scenario"],
            "strategy": config["strategy"],
            "probe_budget": experiment["summary"]["probe_budget_per_step"],
            "probe_cost_budget": config["probe_cost_budget_per_step"],
            "seed": config["seed"],
            "config_hash": experiment["provenance"]["config_hash"],
            "model_version": experiment["provenance"]["model_version"],
        },
        "clocks": {
            "unit": "simulation_step",
            "fields": ["probe_step", "observation_time", "core_ingest_time"],
        },
        "topology": {
            "nodes": topology_nodes,
            "links": [
                {
                    "id": link["link_id"],
                    "source": link["source"],
                    "target": link["target"],
                    "cost": link["cost"],
                }
                for link in links
            ],
            "agents": [
                {
                    "id": agent["agent_id"],
                    "node_id": agent["attached_node"],
                    "region": agent["region"],
                    "failure_domain": agent["failure_domain"],
                }
                for agent in agents
            ],
        },
        "steps": projected_steps,
        "summary": experiment["summary"],
        "provenance": experiment["provenance"],
        "ground_truth_included": True,
    }
    canonical = json.dumps(trace, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    trace["artifact_hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return trace
