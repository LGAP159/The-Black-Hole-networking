from __future__ import annotations

from dataclasses import replace
from math import sqrt
from statistics import mean, stdev
from typing import Any

from .experiment import run_experiment
from .models import SimulationConfig
from .provenance import build_provenance


def _mean_interval(
    values: list[float], bounds: tuple[float, float] | None = None
) -> dict[str, float | int | list[float]]:
    average = mean(values)
    deviation = stdev(values) if len(values) > 1 else 0.0
    margin = 1.96 * deviation / sqrt(len(values)) if len(values) > 1 else 0.0
    low, high = average - margin, average + margin
    if bounds is not None:
        low = max(bounds[0], low)
        high = min(bounds[1], high)
    return {
        "n": len(values),
        "mean": round(average, 6),
        "std": round(deviation, 6),
        "ci95_normal_approx": [round(low, 6), round(high, 6)],
    }


def run_benchmark(config: SimulationConfig, seed_count: int = 20) -> dict[str, Any]:
    """Compare periodic and adaptive policies on paired seeds and equal probe budgets."""
    if seed_count < 2:
        raise ValueError("benchmark precisa de pelo menos 2 sementes")

    metric_rows: dict[str, list[dict[str, Any]]] = {"periodic": [], "adaptive": []}
    sample_metrics = (
        "precision",
        "recall",
        "f1",
        "false_alarm_rate",
        "unknown_rate",
        "direct_coverage",
        "normalized_uncertainty",
        "probe_path_cost",
        "diagnosis_top1_accuracy",
        "diagnosis_top3_accuracy",
        "mean_posterior_on_injected_hypothesis",
    )
    rate_metrics = {
        "precision",
        "recall",
        "f1",
        "false_alarm_rate",
        "unknown_rate",
        "direct_coverage",
        "normalized_uncertainty",
        "diagnosis_top1_accuracy",
        "diagnosis_top3_accuracy",
        "mean_posterior_on_injected_hypothesis",
    }
    for index in range(seed_count):
        run_seed = config.seed + index
        for strategy in ("periodic", "adaptive"):
            run_config = replace(config, seed=run_seed, strategy=strategy)
            result = run_experiment(run_config)
            evaluation = result["summary"]["evaluation"]
            unavailable = evaluation["unavailable_detection"]
            hoc = result["summary"]["final_horizon"]
            cost = result["horizon_metrics"][-1]["cost"]["probe_path_cost_cumulative"]
            metric_rows[strategy].append(
                {
                    "seed": run_seed,
                    "strategy": strategy,
                    "probe_budget_per_step": result["summary"]["probe_budget_per_step"],
                    "precision": unavailable["precision"],
                    "recall": unavailable["recall"],
                    "f1": unavailable["f1"],
                    "false_alarm_rate": unavailable["false_alarm_rate"],
                    "unknown_rate": unavailable["unknown_rate"],
                    "direct_coverage": hoc["inside_fraction"],
                    "normalized_uncertainty": hoc["normalized_uncertainty"],
                    "probe_path_cost": cost,
                    "diagnosis_top1_accuracy": evaluation["diagnosis_top1_accuracy_during_injected_fault"],
                    "diagnosis_top3_accuracy": evaluation["diagnosis_top3_accuracy_during_injected_fault"],
                    "mean_posterior_on_injected_hypothesis": evaluation["mean_posterior_on_injected_hypothesis"],
                }
            )

    aggregate: dict[str, Any] = {}
    for strategy, rows in metric_rows.items():
        aggregate[strategy] = {}
        for metric in sample_metrics:
            values = [float(row[metric]) for row in rows if row[metric] is not None]
            if values:
                bounds = (0.0, 1.0) if metric in rate_metrics else None
                aggregate[strategy][metric] = _mean_interval(values, bounds)

    paired: dict[str, Any] = {}
    periodic_by_seed = {row["seed"]: row for row in metric_rows["periodic"]}
    adaptive_by_seed = {row["seed"]: row for row in metric_rows["adaptive"]}
    for metric in sample_metrics:
        differences = [
            float(adaptive_by_seed[seed][metric]) - float(periodic_by_seed[seed][metric])
            for seed in sorted(periodic_by_seed)
            if adaptive_by_seed[seed][metric] is not None
            and periodic_by_seed[seed][metric] is not None
        ]
        if differences:
            paired[metric] = {
                "adaptive_minus_periodic": _mean_interval(
                    differences, (-1.0, 1.0) if metric in rate_metrics else None
                ),
                "interpretation": "Diferença pareada por semente; positiva não significa melhoria para toda métrica.",
            }

    result = {
        "schema_version": "1.1",
        "benchmark_config": {
            **config.to_dict(),
            "strategy": "periodic_vs_adaptive",
            "seed_count": seed_count,
            "seeds": [config.seed + index for index in range(seed_count)],
        },
        "comparison": "periodic_vs_adaptive_under_equal_probe_count_budget",
        "aggregate_metrics": aggregate,
        "paired_differences": paired,
        "runs": metric_rows,
        "statistical_note": (
            "Intervalos de 95% usam aproximação normal da média; com poucas sementes, a cobertura "
            "pode ser imprecisa. Este benchmark sintético não prova desempenho em redes reais."
        ),
    }
    result["provenance"] = build_provenance(result["benchmark_config"], result)
    return result
