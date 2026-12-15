from __future__ import annotations


class SimulationClock:
    """Integer-step clock for deterministic simulation and replay."""

    def __init__(self, start_step: int = 0) -> None:
        if start_step < 0:
            raise ValueError("start_step não pode ser negativo")
        self._step = start_step

    @property
    def now(self) -> int:
        return self._step

    def after(self, delay_steps: int) -> int:
        if delay_steps < 0:
            raise ValueError("delay_steps não pode ser negativo")
        return self._step + delay_steps

    def advance(self) -> int:
        self._step += 1
        return self._step
