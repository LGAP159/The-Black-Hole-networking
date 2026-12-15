from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
import math


class KnowledgeState(StrEnum):
    OBSERVED = "observed"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


class Reachability(StrEnum):
    REACHABLE = "reachable"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class HorizonZone(StrEnum):
    INSIDE = "inside"
    FRONTIER = "frontier"
    OUTSIDE = "outside"


@dataclass(frozen=True)
class Node:
    node_id: str
    region: str
    criticality: float = 1.0


@dataclass(frozen=True)
class ObserverAgent:
    agent_id: str
    region: str
    failure_domain: str
    attached_node: str


@dataclass(frozen=True)
class Link:
    link_id: str
    source: str
    target: str
    cost: float = 1.0


@dataclass(frozen=True)
class Observation:
    observation_id: str
    node_id: str
    agent_id: str
    observed_step: int
    received_step: int
    responded: bool
    path_links: tuple[str, ...]


@dataclass(frozen=True)
class HeartbeatObservation:
    heartbeat_id: str
    agent_id: str
    observed_step: int
    received: bool


@dataclass(frozen=True)
class Estimate:
    step: int
    node_id: str
    reachability: Reachability
    knowledge: KnowledgeState
    horizon_zone: HorizonZone
    confidence: float
    probability_unavailable: float
    last_observation_step: int | None
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class CorrelatedEvent:
    kind: str
    region: str
    observed_step: int
    detected_step: int
    missing_fraction: float
    note: str


@dataclass(frozen=True)
class SimulationConfig:
    seed: int = 7
    node_count: int = 12
    agent_count: int = 3
    steps: int = 30
    packet_loss: float = 0.10
    core_link_loss: float = 0.02
    max_delay_steps: int = 1
    max_buffered_observations: int = 10_000
    scenario: str = "baseline"
    topology_family: str = "regional-chain"
    observer_coupling: float = 0.0
    estimator_mode: str = "bayes-independent"
    hmm_failure_probability: float = 0.01
    hmm_recovery_probability: float = 0.20
    fault_start: int = 10
    fault_duration: int = 6
    freshness_window_steps: int = 3
    prior_unavailable: float = 0.05
    assumed_response_if_unavailable: float = 0.01
    inference_threshold: float = 0.90
    minimum_independent_agents: int = 2
    strategy: str = "periodic"
    probe_budget_per_step: int | None = None
    probe_cost_budget_per_step: float | None = None
    strict_invariants: bool = False

    def validate(self) -> None:
        if self.node_count < 1:
            raise ValueError("node_count precisa ser pelo menos 1")
        if self.agent_count < 1:
            raise ValueError("agent_count precisa ser pelo menos 1")
        if self.steps < 1:
            raise ValueError("steps precisa ser pelo menos 1")
        if self.max_delay_steps < 0:
            raise ValueError("max_delay_steps não pode ser negativo")
        if self.max_buffered_observations < 1:
            raise ValueError("max_buffered_observations precisa ser pelo menos 1")
        if self.fault_start < 0 or self.fault_duration < 1:
            raise ValueError("fault_start deve ser >= 0 e fault_duration >= 1")
        if self.freshness_window_steps < 1:
            raise ValueError("freshness_window_steps precisa ser pelo menos 1")
        for name in (
            "packet_loss",
            "core_link_loss",
            "prior_unavailable",
            "assumed_response_if_unavailable",
            "inference_threshold",
            "observer_coupling",
            "hmm_failure_probability",
            "hmm_recovery_probability",
        ):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} deve estar entre 0 e 1")
        if self.prior_unavailable in (0.0, 1.0):
            raise ValueError("prior_unavailable deve estar entre 0 e 1, sem incluir os extremos")
        if self.assumed_response_if_unavailable in (0.0, 1.0):
            raise ValueError("assumed_response_if_unavailable deve estar entre 0 e 1, sem incluir os extremos")
        if self.minimum_independent_agents < 1:
            raise ValueError("minimum_independent_agents precisa ser pelo menos 1")
        if self.probe_budget_per_step is not None and self.probe_budget_per_step < 1:
            raise ValueError("probe_budget_per_step precisa ser pelo menos 1")
        if self.probe_cost_budget_per_step is not None and (
            not math.isfinite(self.probe_cost_budget_per_step)
            or self.probe_cost_budget_per_step <= 0.0
        ):
            raise ValueError("probe_cost_budget_per_step precisa ser positivo e finito")
        if self.strategy not in {"periodic", "adaptive", "adaptive-dependency"}:
            raise ValueError("strategy deve ser periodic, adaptive ou adaptive-dependency")
        if self.estimator_mode not in {"bayes-independent", "hmm-temporal"}:
            raise ValueError("estimator_mode deve ser bayes-independent ou hmm-temporal")
        if self.scenario not in {
            "baseline",
            "node-outage",
            "region-partition",
            "correlated-outage",
            "link-outage",
            "agent-outage",
            "intermittent-node-outage",
            "multi-fault",
        }:
            raise ValueError("scenario inválido")
        if self.topology_family not in {
            "regional-chain",
            "regional-ring",
            "regional-star",
            "regional-mesh",
        }:
            raise ValueError("topology_family inválida")
        if self.scenario in {"link-outage", "region-partition"} and self.node_count < 4:
            raise ValueError("link-outage e region-partition precisam de pelo menos 4 nós")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
