from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass

from .models import Link, Node, ObserverAgent, SimulationConfig


@dataclass(frozen=True)
class Topology:
    nodes: tuple[Node, ...]
    links: tuple[Link, ...]
    agents: tuple[ObserverAgent, ...]
    core_node_id: str
    region_gateways: dict[str, str]


def build_topology(config: SimulationConfig) -> Topology:
    """Build a deterministic regional graph with local stars and a gateway backbone."""
    region_count = min(3, max(1, config.node_count // 2))
    nodes: list[Node] = []
    by_region: dict[str, list[str]] = defaultdict(list)
    for index in range(config.node_count):
        region_index = min(index * region_count // config.node_count, region_count - 1)
        region = f"region-{region_index:02d}"
        node_id = f"node-{index:03d}"
        nodes.append(Node(node_id=node_id, region=region, criticality=1.0 if index == 0 else 0.5))
        by_region[region].append(node_id)

    gateways = {region: member_ids[0] for region, member_ids in by_region.items()}
    links: list[Link] = []
    for region, member_ids in by_region.items():
        gateway = gateways[region]
        for node_id in member_ids[1:]:
            links.append(Link(f"local:{gateway}:{node_id}", gateway, node_id, cost=1.0))

    ordered_regions = sorted(gateways)
    backbone_pairs: list[tuple[str, str]] = []
    if config.topology_family in {"regional-chain", "regional-ring"}:
        backbone_pairs.extend(zip(ordered_regions, ordered_regions[1:]))
        if config.topology_family == "regional-ring" and len(ordered_regions) > 2:
            backbone_pairs.append((ordered_regions[0], ordered_regions[-1]))
    elif config.topology_family == "regional-star":
        center = ordered_regions[len(ordered_regions) // 2]
        backbone_pairs.extend((center, region) for region in ordered_regions if region != center)
    elif config.topology_family == "regional-mesh":
        backbone_pairs.extend(
            (ordered_regions[left], ordered_regions[right])
            for left in range(len(ordered_regions))
            for right in range(left + 1, len(ordered_regions))
        )
    for first, second in backbone_pairs:
        left, right = sorted((first, second))
        links.append(
            Link(
                f"backbone:{left}:{right}",
                gateways[left],
                gateways[right],
                cost=2.0,
            )
        )

    core_region = ordered_regions[len(ordered_regions) // 2]
    core_node_id = gateways[core_region]
    independent_domain_count = max(
        1,
        config.agent_count - round(config.observer_coupling * (config.agent_count - 1)),
    )
    agents_list: list[ObserverAgent] = []
    for index in range(config.agent_count):
        domain_index = index % independent_domain_count
        region = ordered_regions[domain_index % len(ordered_regions)]
        attached_node = gateways[region]
        agents_list.append(
            ObserverAgent(
                agent_id=f"agent-{index:02d}",
                region=region,
                failure_domain=f"observer-domain:{domain_index}",
                attached_node=attached_node,
            )
        )
    agents = tuple(agents_list)
    return Topology(tuple(nodes), tuple(links), agents, core_node_id, gateways)


def active_link_ids(config: SimulationConfig, topology: Topology, step: int) -> set[str]:
    active_links = {link.link_id for link in topology.links}
    fault_active = config.fault_start <= step < config.fault_start + config.fault_duration
    if fault_active and config.scenario in {"link-outage", "region-partition", "multi-fault"}:
        target_link = "backbone:region-00:region-01"
        if config.scenario == "region-partition":
            active_links = {
                link_id
                for link_id in active_links
                if not (
                    link_id.startswith("backbone:")
                    and "region-00" in link_id.split(":")
                )
            }
        elif target_link in active_links:
            active_links.remove(target_link)
    return active_links


def service_available(config: SimulationConfig, node: Node, step: int) -> bool:
    fault_active = config.fault_start <= step < config.fault_start + config.fault_duration
    if not fault_active:
        return True
    if config.scenario == "node-outage" and node.node_id == "node-000":
        return False
    if config.scenario in {"multi-fault", "intermittent-node-outage"}:
        if node.node_id == "node-000" and (
            config.scenario == "multi-fault"
            or (step - config.fault_start) % 2 == 0
        ):
            return False
    if config.scenario == "correlated-outage" and node.region == "region-00":
        return False
    return True


def shortest_path(
    topology: Topology,
    source: str,
    target: str,
    enabled_link_ids: set[str] | None = None,
) -> tuple[str, ...] | None:
    if source == target:
        return ()
    enabled = (
        {link.link_id for link in topology.links}
        if enabled_link_ids is None
        else enabled_link_ids
    )
    adjacency: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for link in topology.links:
        if link.link_id in enabled:
            adjacency[link.source].append((link.target, link.link_id))
            adjacency[link.target].append((link.source, link.link_id))
    queue = deque([source])
    previous: dict[str, tuple[str, str] | None] = {source: None}
    while queue:
        current = queue.popleft()
        for neighbor, link_id in sorted(adjacency[current]):
            if neighbor in previous:
                continue
            previous[neighbor] = (current, link_id)
            if neighbor == target:
                path: list[str] = []
                cursor = target
                while previous[cursor] is not None:
                    parent, used_link = previous[cursor]  # type: ignore[misc]
                    path.append(used_link)
                    cursor = parent
                return tuple(reversed(path))
            queue.append(neighbor)
    return None


def reachable_from_core(
    topology: Topology, enabled_link_ids: set[str]
) -> set[str]:
    adjacency: dict[str, list[str]] = defaultdict(list)
    for link in topology.links:
        if link.link_id in enabled_link_ids:
            adjacency[link.source].append(link.target)
            adjacency[link.target].append(link.source)
    visited = {topology.core_node_id}
    queue = deque([topology.core_node_id])
    while queue:
        current = queue.popleft()
        for neighbor in adjacency[current]:
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    return visited
