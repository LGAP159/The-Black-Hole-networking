from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .benchmark import run_benchmark
from .experiment import run_experiment, write_experiment
from .models import SimulationConfig
from .observability_study import run_observability_study, write_study_artifacts
from .redteam import run_prior_shift_study
from .visualization_trace import build_visualization_trace
from .viewer import serve_and_open_3d, write_visualization_trace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="black-hole-networking",
        description="Executa um experimento reproduzível de observabilidade de rede sintética.",
    )
    parser.add_argument("--seed", type=int, default=7, help="semente do experimento")
    parser.add_argument("--nodes", type=int, default=12, help="quantidade de nós simulados")
    parser.add_argument("--agents", type=int, default=3, help="quantidade de agentes observadores")
    parser.add_argument("--steps", type=int, default=30, help="passos temporais")
    parser.add_argument("--packet-loss", type=float, default=0.10, help="perda independente de sondagem (0 a 1)")
    parser.add_argument("--core-link-loss", type=float, default=0.02, help="chance de agente ficar sem o núcleo em um passo")
    parser.add_argument("--max-delay", type=int, default=1, help="atraso máximo em passos")
    parser.add_argument(
        "--scenario",
        choices=("baseline", "node-outage", "region-partition", "correlated-outage", "link-outage", "agent-outage", "intermittent-node-outage", "multi-fault"),
        default="baseline",
        help="cenário sintético controlado",
    )
    parser.add_argument("--topology-family", choices=("regional-chain", "regional-ring", "regional-star", "regional-mesh"), default="regional-chain", help="família da topologia regional")
    parser.add_argument("--observer-coupling", type=float, default=0.0, help="acoplamento entre domínios de falha de observadores (0 independente, 1 compartilhado)")
    parser.add_argument("--estimator-mode", choices=("bayes-independent", "hmm-temporal"), default="bayes-independent", help="modelo de estado do estimador")
    parser.add_argument("--fault-start", type=int, default=10, help="passo inicial da falha")
    parser.add_argument("--fault-duration", type=int, default=6, help="duração da falha em passos")
    parser.add_argument("--strategy", choices=("periodic", "adaptive", "adaptive-dependency"), default="periodic", help="política de sondagem")
    parser.add_argument("--probe-budget", type=int, help="sondagens permitidas por passo; padrão: uma por nó")
    parser.add_argument("--probe-cost-budget", type=float, help="limite de custo de caminho por passo")
    parser.add_argument("--strict-invariants", action="store_true", help="verifica invariantes estruturais ao final de cada execução")
    parser.add_argument("--benchmark-seeds", type=int, default=0, help="se maior que zero, compara periodic/adaptive em N sementes")
    parser.add_argument("--observability-study", action="store_true", help="executa a varredura E13 de orçamento, perdas e atraso")
    parser.add_argument("--prior-shift-study", action="store_true", help="mede calibração e abstenção sob priors deliberadamente desviados")
    parser.add_argument("--assumed-priors", type=float, nargs="+", default=[0.01, 0.05, 0.2, 0.5], help="priors de indisponibilidade para o red-team")
    parser.add_argument("--study-budgets", type=int, nargs="+", default=[2, 4, 6], help="orçamentos por passo para E13")
    parser.add_argument("--study-packet-losses", type=float, nargs="+", default=[0.0, 0.1, 0.3], help="perdas de sondagem para E13")
    parser.add_argument("--study-core-link-losses", type=float, nargs="+", default=[0.0, 0.1, 0.3], help="perdas de retorno para E13")
    parser.add_argument("--study-delays", type=int, nargs="+", default=[0, 1, 3], help="atrasos máximos em passos para E13")
    parser.add_argument("--study-topologies", choices=("regional-chain", "regional-ring", "regional-star", "regional-mesh"), nargs="+", default=None, help="topologias para a varredura E13")
    parser.add_argument("--study-nodes", type=int, nargs="+", default=None, help="tamanhos de rede para a varredura E13")
    parser.add_argument("--study-couplings", type=float, nargs="+", default=None, help="níveis de acoplamento entre observadores para E13")
    parser.add_argument("--study-cost-budgets", type=float, nargs="+", default=None, help="limites de custo de caminho por passo para E13")
    parser.add_argument("--study-estimators", choices=("bayes-independent", "hmm-temporal"), nargs="+", default=None, help="estimadores para a varredura E13")
    parser.add_argument("--study-seeds", type=int, default=20, help="sementes pareadas por célula E13")
    parser.add_argument("--output", type=Path, help="arquivo JSON para salvar o experimento completo")
    parser.add_argument("--view-3d", action="store_true", help="gera ou carrega um rastro e abre o visualizador 3D local")
    parser.add_argument("--trace", type=Path, help="rastro JSON existente para abrir com --view-3d")
    return parser


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    config = SimulationConfig(
        seed=args.seed,
        node_count=args.nodes,
        agent_count=args.agents,
        steps=args.steps,
        packet_loss=args.packet_loss,
        core_link_loss=args.core_link_loss,
        max_delay_steps=args.max_delay,
        scenario=args.scenario,
        topology_family=args.topology_family,
        observer_coupling=args.observer_coupling,
        estimator_mode=args.estimator_mode,
        fault_start=args.fault_start,
        fault_duration=args.fault_duration,
        strategy=args.strategy,
        probe_budget_per_step=args.probe_budget,
        probe_cost_budget_per_step=args.probe_cost_budget,
        strict_invariants=args.strict_invariants,
    )
    try:
        if args.trace and not args.view_3d:
            raise ValueError("--trace só pode ser usado junto com --view-3d")
        if args.view_3d:
            if args.benchmark_seeds > 0 or args.observability_study or args.prior_shift_study:
                raise ValueError("--view-3d aceita uma execução individual, não estudos agregados")
            if args.trace:
                loaded = json.loads(args.trace.read_text(encoding="utf-8"))
                trace = (
                    loaded
                    if loaded.get("schema_version") == "1.0.0" and "steps" in loaded
                    else build_visualization_trace(loaded)
                )
                trace_path = args.trace if trace is loaded else args.trace.with_name(args.trace.stem + ".3d.json")
                if trace is not loaded:
                    write_visualization_trace(trace, trace_path)
            else:
                experiment = run_experiment(config)
                trace = build_visualization_trace(experiment)
                if args.output:
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    write_experiment(experiment, str(args.output))
                    trace_path = args.output.with_name(args.output.stem + ".3d.json")
                else:
                    trace_path = Path("experiments/results/visualizations") / (
                        f"{config.scenario}-{config.strategy}-b{experiment['summary']['probe_budget_per_step']}"
                        f"-s{config.seed}-{experiment['provenance']['config_hash'][:12]}.json"
                    )
                write_visualization_trace(trace, trace_path)
            web_dir = Path(__file__).resolve().parent.parent / "visualization" / "frontend"
            print(f"Rastro visual: {trace_path}")
            serve_and_open_3d(trace_path, web_dir)
            return 0
        result = (
            run_prior_shift_study(
                config,
                assumed_priors=args.assumed_priors,
                seed_count=args.study_seeds,
            )
            if args.prior_shift_study
            else run_observability_study(
                config,
                budgets=args.study_budgets,
                packet_losses=args.study_packet_losses,
                core_link_losses=args.study_core_link_losses,
                delays=args.study_delays,
                topology_families=args.study_topologies,
                node_counts=args.study_nodes,
                observer_couplings=args.study_couplings,
                cost_budgets=args.study_cost_budgets,
                estimator_modes=args.study_estimators,
                seed_count=args.study_seeds,
            )
            if args.observability_study
            else run_benchmark(config, args.benchmark_seeds)
            if args.benchmark_seeds > 0
            else run_experiment(config)
        )
        if args.output:
            if result.get("study") == "E13 Observability Limit Study":
                artifacts = write_study_artifacts(result, args.output)
                print(f"Configuração: {artifacts['configuration']}")
                print(f"Resultados brutos: {artifacts['raw_results']}")
                print(f"Relatório agregado: {artifacts['aggregate_report']}")
            else:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                write_experiment(result, str(args.output))
        if "summary" in result:
            summary = result["summary"]
        elif "aggregates" in result:
            summary = {
                "study": result["study"],
                "aggregates": result["aggregates"],
                "paired_differences": result.get("paired_differences", []),
                "empirical_knee_heuristics": result.get("empirical_knee_heuristics", []),
                "statistical_note": result.get("statistical_note"),
            }
        else:
            summary = {
                "aggregate_metrics": result["aggregate_metrics"],
                "paired_differences": result["paired_differences"],
                "statistical_note": result["statistical_note"],
            }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if args.output:
            print(f"\nExperimento salvo em: {args.output}")
    except (OSError, ValueError) as error:
        print(f"Erro ao executar experimento: {error}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
