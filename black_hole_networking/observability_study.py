from __future__ import annotations

from dataclasses import replace
import hashlib
from itertools import product
import itertools
import json
import math
import random
import statistics
from pathlib import Path
from typing import Any

from .benchmark import _mean_interval
from .experiment import run_experiment
from .models import SimulationConfig
from .provenance import build_provenance

E13_STRATEGIES = ("periodic", "adaptive", "adaptive-dependency")


def _paired_statistics(differences: list[float]) -> dict[str, Any]:
    count = len(differences)
    average = sum(differences) / count
    deviation = statistics.stdev(differences) if count > 1 else 0.0
    summary = _mean_interval(differences)
    observed = abs(average)
    extreme = 0
    if count <= 10:
        signs = itertools.product((-1.0, 1.0), repeat=count)
        trials = 2 ** count
        for sign_vector in signs:
            permuted = abs(sum(value * sign for value, sign in zip(differences, sign_vector)) / count)
            extreme += permuted >= observed - 1e-12
    else:
        seed_material = ",".join(f"{value:.12g}" for value in differences).encode("ascii")
        rng = random.Random(int.from_bytes(hashlib.sha256(seed_material).digest()[:8], "big"))
        trials = 10_000
        for _ in range(trials):
            permuted = abs(sum(value * rng.choice((-1.0, 1.0)) for value in differences) / count)
            extreme += permuted >= observed - 1e-12
    summary.update({
        "paired_permutation_p_two_sided": (extreme + 1) / (trials + 1),
        "cohen_dz": round(average / deviation, 6) if deviation else (0.0 if average == 0 else None),
        "n_pairs": count,
    })
    return summary


def run_observability_study(
    config: SimulationConfig,
    *,
    budgets: list[int],
    packet_losses: list[float],
    core_link_losses: list[float],
    delays: list[int],
    topology_families: list[str] | None = None,
    node_counts: list[int] | None = None,
    observer_couplings: list[float] | None = None,
    cost_budgets: list[float | None] | None = None,
    estimator_modes: list[str] | None = None,
    seed_count: int = 20,
) -> dict[str, Any]:
    """Run a paired E13 sweep for the current synthetic topology family."""
    if seed_count < 2:
        raise ValueError("E13 precisa de pelo menos 2 sementes")
    if not budgets or any(value < 1 for value in budgets):
        raise ValueError("budgets precisa conter valores positivos")
    if not packet_losses or any(not 0.0 <= value <= 1.0 for value in packet_losses):
        raise ValueError("packet_losses deve conter valores entre 0 e 1")
    if not core_link_losses or any(not 0.0 <= value <= 1.0 for value in core_link_losses):
        raise ValueError("core_link_losses deve conter valores entre 0 e 1")
    if not delays or any(value < 0 for value in delays):
        raise ValueError("delays deve conter valores não negativos")
    topology_families = topology_families or [config.topology_family]
    node_counts = node_counts or [config.node_count]
    observer_couplings = observer_couplings or [config.observer_coupling]
    cost_budgets = cost_budgets or [config.probe_cost_budget_per_step]
    estimator_modes = estimator_modes or [config.estimator_mode]
    if any(value < 1 for value in node_counts):
        raise ValueError("node_counts precisa conter valores positivos")
    if any(not 0.0 <= value <= 1.0 for value in observer_couplings):
        raise ValueError("observer_couplings deve ficar entre 0 e 1")
    if any(
        value is not None and (not math.isfinite(value) or value <= 0.0)
        for value in cost_budgets
    ):
        raise ValueError("cost_budgets deve conter limites positivos ou None")
    valid_topologies = {"regional-chain", "regional-ring", "regional-star", "regional-mesh"}
    if any(family not in valid_topologies for family in topology_families):
        raise ValueError("topology_families contém família inválida")
    if any(mode not in {"bayes-independent", "hmm-temporal"} for mode in estimator_modes):
        raise ValueError("estimator_modes contém estimador inválido")

    rows: list[dict[str, Any]] = []
    settings = list(product(
        node_counts, budgets, packet_losses, core_link_losses, delays,
        topology_families, observer_couplings, cost_budgets, estimator_modes,
    ))
    for node_count, budget, packet_loss, core_link_loss, delay, topology_family, coupling, cost_budget, estimator_mode in settings:
        for seed_offset in range(seed_count):
            seed = config.seed + seed_offset
            for strategy in E13_STRATEGIES:
                run_config = replace(
                    config,
                    seed=seed,
                    strategy=strategy,
                    probe_budget_per_step=budget,
                    packet_loss=packet_loss,
                    core_link_loss=core_link_loss,
                    max_delay_steps=delay,
                    topology_family=topology_family,
                    node_count=node_count,
                    observer_coupling=coupling,
                    probe_cost_budget_per_step=cost_budget,
                    estimator_mode=estimator_mode,
                    strict_invariants=True,
                )
                result = run_experiment(run_config)
                evaluation = result["summary"]["evaluation"]
                final_hoc = result["summary"]["final_horizon"]
                delay_metric = final_hoc["perception_delay_steps"]
                rows.append(
                    {
                        "budget": budget,
                        "packet_loss": packet_loss,
                        "core_link_loss": core_link_loss,
                        "max_delay_steps": delay,
                        "topology_family": topology_family,
                        "node_count": node_count,
                        "observer_coupling": coupling,
                        "cost_budget_per_step": cost_budget,
                        "estimator_mode": estimator_mode,
                        "seed": seed,
                        "strategy": strategy,
                        "probe_cost": result["horizon_metrics"][-1]["cost"]["probe_path_cost_cumulative"],
                        "direct_coverage": final_hoc["inside_fraction"],
                        "unknown_rate": evaluation["unavailable_detection"]["unknown_rate"],
                        "normalized_uncertainty": final_hoc["normalized_uncertainty"],
                        "perception_delay_mean": delay_metric["mean"],
                        "brier_score": evaluation["probabilistic_quality"]["brier_score"],
                        "service_availability_brier": evaluation["probabilistic_quality"]["service_availability_proxy_brier"],
                        "log_loss": evaluation["probabilistic_quality"]["log_loss"],
                        "ece_10_bins": evaluation["probabilistic_quality"]["ece_10_bins"],
                        "abstention_coverage": evaluation["abstention"]["coverage"],
                        "abstention_risk": evaluation["abstention"]["risk_when_not_abstaining"],
                        "diagnosis_top1": evaluation["diagnosis_top1_accuracy_during_injected_fault"],
                        "service_availability_recall": evaluation["service_availability_detection"]["recall"],
                        "result_hash": result["provenance"]["result_hash"],
                    }
                )

    metric_names = (
        "probe_cost",
        "direct_coverage",
        "unknown_rate",
        "normalized_uncertainty",
        "perception_delay_mean",
        "brier_score",
        "service_availability_brier",
        "log_loss",
        "ece_10_bins",
        "abstention_coverage",
        "abstention_risk",
        "diagnosis_top1",
        "service_availability_recall",
    )
    grouped: dict[tuple[Any, ...], dict[str, list[dict[str, Any]]]] = {}
    for row in rows:
        key = (row["node_count"], row["budget"], row["packet_loss"], row["core_link_loss"],
               row["max_delay_steps"], row["topology_family"], row["observer_coupling"],
               row["cost_budget_per_step"], row["estimator_mode"])
        grouped.setdefault(key, {strategy: [] for strategy in E13_STRATEGIES})[row["strategy"]].append(row)

    summaries: list[dict[str, Any]] = []
    for key, strategies in sorted(grouped.items()):
        setting = dict(zip(
            ("node_count", "budget", "packet_loss", "core_link_loss", "max_delay_steps",
             "topology_family", "observer_coupling", "cost_budget_per_step", "estimator_mode"),
            key,
        ))
        summary: dict[str, Any] = {**setting, "strategies": {}}
        for strategy, strategy_rows in strategies.items():
            summary["strategies"][strategy] = {}
            for metric in metric_names:
                values = [float(row[metric]) for row in strategy_rows if row[metric] is not None]
                if values:
                    summary["strategies"][strategy][metric] = _mean_interval(values)
        summaries.append(summary)

    paired_differences: list[dict[str, Any]] = []
    setting_fields = (
        "node_count", "packet_loss", "core_link_loss", "max_delay_steps",
        "topology_family", "observer_coupling", "cost_budget_per_step", "estimator_mode",
    )
    summary_keys = {
        tuple(item[field] for field in (*setting_fields, "budget")): item
        for item in summaries
    }
    for full_key, summary in summary_keys.items():
        key = full_key[:-1]
        run_group = [
            row for row in rows
            if tuple(row[field] for field in (*setting_fields, "budget"))
            == (*key, summary["budget"])
        ]
        by_seed = {
            strategy: {row["seed"]: row for row in run_group if row["strategy"] == strategy}
            for strategy in E13_STRATEGIES
        }
        comparison_results: dict[str, Any] = {}
        for strategy, comparison_name in (
            ("adaptive", "adaptive_minus_periodic"),
            ("adaptive-dependency", "adaptive_dependency_minus_periodic"),
        ):
            differences: dict[str, Any] = {}
            for metric in metric_names:
                deltas = [
                    float(by_seed[strategy][seed][metric]) - float(by_seed["periodic"][seed][metric])
                    for seed in sorted(by_seed["periodic"])
                    if seed in by_seed[strategy]
                    and by_seed[strategy][seed][metric] is not None
                    and by_seed["periodic"][seed][metric] is not None
                ]
                if deltas:
                    differences[metric] = _paired_statistics(deltas)
            comparison_results[comparison_name] = differences
        paired_differences.append({**summary, **comparison_results})

    permutation_tests = [
        (stats["paired_permutation_p_two_sided"], cell_index, comparison_name, metric)
        for cell_index, cell in enumerate(paired_differences)
        for comparison_name in ("adaptive_minus_periodic", "adaptive_dependency_minus_periodic")
        for metric, stats in cell[comparison_name].items()
    ]
    running_adjustment = 0.0
    test_count = len(permutation_tests)
    for rank, (p_value, cell_index, comparison_name, metric) in enumerate(
        sorted(permutation_tests, key=lambda item: item[0])
    ):
        adjusted = min(1.0, p_value * (test_count - rank))
        running_adjustment = max(running_adjustment, adjusted)
        paired_differences[cell_index][comparison_name][metric][
            "p_holm_adjusted"
        ] = round(running_adjustment, 6)

    knee_groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for summary in summaries:
        group_key = tuple(summary[field] for field in setting_fields)
        knee_groups.setdefault(group_key, []).append(summary)
    empirical_knees: list[dict[str, Any]] = []
    for key, budget_rows in knee_groups.items():
        ordered = sorted(budget_rows, key=lambda row: row["budget"])
        for strategy in E13_STRATEGIES:
            knee_budget = None
            for previous, current in zip(ordered, ordered[1:]):
                previous_h = previous["strategies"][strategy].get("normalized_uncertainty", {}).get("mean")
                current_h = current["strategies"][strategy].get("normalized_uncertainty", {}).get("mean")
                if previous_h is not None and current_h is not None and previous_h - current_h < 0.02:
                    knee_budget = current["budget"]
                    break
            empirical_knees.append({
                **dict(zip(setting_fields, key)),
                "strategy": strategy,
                "budget": knee_budget,
                "rule": "first adjacent budget increase with <0.02 absolute uncertainty reduction",
            })

    result = {
        "schema_version": "1.0",
        "study": "E13 Observability Limit Study",
        "topology_scope": "regional local-star graphs with chain, ring, star, or mesh gateway backbones",
        "study_config": {
            "base_config": config.to_dict(),
            "budgets": budgets,
            "packet_losses": packet_losses,
            "core_link_losses": core_link_losses,
            "delays": delays,
            "topology_families": topology_families,
            "node_counts": node_counts,
            "observer_couplings": observer_couplings,
            "cost_budgets": cost_budgets,
            "estimator_modes": estimator_modes,
            "seed_count": seed_count,
            "strategies": list(E13_STRATEGIES),
        },
        "raw_runs": rows,
        "aggregates": summaries,
        "paired_differences": paired_differences,
        "empirical_knee_heuristics": empirical_knees,
        "statistical_note": (
            "Diferenças pareadas usam permutação bilateral por troca de sinal; até 10 pares são exatas, "
            "acima disso usam 10.000 amostras determinísticas. P-valores têm ajuste Holm global; "
            "intervalos reportados continuam sendo aproximações normais."
        ),
        "interpretation_limit": (
            "Resultados empíricos condicionados à topologia e aos pressupostos simulados; "
            "não constituem limite teórico universal."
        ),
    }
    result["provenance"] = build_provenance(result["study_config"], result)
    return result


def write_study_artifacts(result: dict[str, Any], manifest_path: str | Path) -> dict[str, str]:
    """Write config, raw runs, and aggregate report as separate traceable artifacts."""
    manifest_file = Path(manifest_path)
    base_dir = manifest_file.parent
    stem = manifest_file.stem
    config_path = base_dir / "configurations" / f"{stem}.config.json"
    raw_path = base_dir / "raw" / f"{stem}.raw.json"
    report_path = base_dir / "reports" / f"{stem}.report.json"
    for path in (config_path, raw_path, report_path, manifest_file):
        path.parent.mkdir(parents=True, exist_ok=True)

    config_artifact = {
        "study": result["study"],
        "study_config": result["study_config"],
        "provenance": result["provenance"],
    }
    raw_artifact = {
        "study": result["study"],
        "raw_runs": result["raw_runs"],
        "provenance": result["provenance"],
    }
    report_artifact = {
        key: value
        for key, value in result.items()
        if key not in {"study_config", "raw_runs", "provenance"}
    }
    report_artifact["provenance"] = result["provenance"]

    artifacts = {
        "configuration": str(config_path.relative_to(base_dir)),
        "raw_results": str(raw_path.relative_to(base_dir)),
        "aggregate_report": str(report_path.relative_to(base_dir)),
    }
    manifest = {
        "schema_version": "1.0",
        "study": result["study"],
        "artifacts": artifacts,
        "provenance": result["provenance"],
    }
    for path, payload in (
        (config_path, config_artifact),
        (raw_path, raw_artifact),
        (report_path, report_artifact),
        (manifest_file, manifest),
    ):
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return {**artifacts, "manifest": str(manifest_file)}
