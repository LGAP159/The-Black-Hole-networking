from __future__ import annotations

from dataclasses import replace
from typing import Any

from .benchmark import _mean_interval
from .experiment import run_experiment
from .models import SimulationConfig
from .provenance import build_provenance


def run_prior_shift_study(
    config: SimulationConfig, *, assumed_priors: list[float], seed_count: int = 20
) -> dict[str, Any]:
    """Measure calibration and abstention under deliberately shifted priors."""
    if seed_count < 2:
        raise ValueError("red-team precisa de pelo menos 2 sementes")
    if not assumed_priors or any(not 0.0 < prior < 1.0 for prior in assumed_priors):
        raise ValueError("assumed_priors deve conter valores entre 0 e 1, sem os extremos")

    rows: list[dict[str, Any]] = []
    for prior in assumed_priors:
        for offset in range(seed_count):
            run_config = replace(
                config,
                seed=config.seed + offset,
                prior_unavailable=prior,
                strict_invariants=True,
            )
            result = run_experiment(run_config)
            evaluation = result["summary"]["evaluation"]
            unavailable = evaluation["unavailable_detection"]
            confusion = unavailable["confusion_counts"]
            classified_total = sum(confusion.values())
            rows.append(
                {
                    "assumed_prior_unavailable": prior,
                    "seed": run_config.seed,
                    "scenario": run_config.scenario,
                    "empirical_unavailable_rate": (
                        (confusion["true_positive"] + confusion["false_negative_including_unknown"])
                        / classified_total
                        if classified_total
                        else 0.0
                    ),
                    "brier_score": evaluation["probabilistic_quality"]["brier_score"],
                    "log_loss": evaluation["probabilistic_quality"]["log_loss"],
                    "ece_10_bins": evaluation["probabilistic_quality"]["ece_10_bins"],
                    "abstention_coverage": evaluation["abstention"]["coverage"],
                    "abstention_risk": evaluation["abstention"]["risk_when_not_abstaining"],
                }
            )

    aggregates: list[dict[str, Any]] = []
    for prior in assumed_priors:
        prior_rows = [row for row in rows if row["assumed_prior_unavailable"] == prior]
        metric_summary = {}
        for metric in (
            "empirical_unavailable_rate",
            "brier_score",
            "log_loss",
            "ece_10_bins",
            "abstention_coverage",
            "abstention_risk",
        ):
            values = [float(row[metric]) for row in prior_rows if row[metric] is not None]
            if values:
                metric_summary[metric] = _mean_interval(
                    values, (0.0, 1.0) if metric != "log_loss" else None
                )
        aggregates.append({"assumed_prior_unavailable": prior, "metrics": metric_summary})

    result = {
        "schema_version": "1.0",
        "study": "Red-team prior shift",
        "study_config": {
            "base_config": config.to_dict(),
            "assumed_priors": assumed_priors,
            "seed_count": seed_count,
        },
        "raw_runs": rows,
        "aggregates": aggregates,
        "note": "A calibração medida é condicionada ao cenário sintético, à topologia e à prevalência empírica de falhas.",
    }
    result["provenance"] = build_provenance(result["study_config"], result)
    return result
