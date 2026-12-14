from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .experiment import run_experiment, write_experiment
from .models import SimulationConfig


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
        choices=("baseline", "node-outage", "region-partition", "correlated-outage"),
        default="baseline",
        help="cenário sintético controlado",
    )
    parser.add_argument("--fault-start", type=int, default=10, help="passo inicial da falha")
    parser.add_argument("--fault-duration", type=int, default=6, help="duração da falha em passos")
    parser.add_argument("--output", type=Path, help="arquivo JSON para salvar o experimento completo")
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
        fault_start=args.fault_start,
        fault_duration=args.fault_duration,
    )
    try:
        result = run_experiment(config)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_experiment(result, str(args.output))
        print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
        if args.output:
            print(f"\nExperimento salvo em: {args.output}")
    except (OSError, ValueError) as error:
        print(f"Erro ao executar experimento: {error}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
