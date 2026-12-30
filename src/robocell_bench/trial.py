"""Run a policy with public observations and preserve the evaluator's score."""

from dataclasses import dataclass
from typing import Protocol, TypeVar, final, override

from robocell_core.contracts import Observation, Policy

from robocell_bench.trace import Decision, Step, Trace

_LIMIT = "Simulation exceeded the trial decision limit"
_Report_co = TypeVar("_Report_co", covariant=True)


class _Simulation(Protocol[_Report_co]):
    """Deliver one observation per tick and score the completed trial."""

    def reset(self, seed: int) -> Observation: ...
    def finished(self) -> bool: ...
    def step(self, decision: Decision) -> Observation: ...
    def metrics(self) -> _Report_co: ...


class _Experiment(Protocol[_Report_co]):
    """Keep evaluator access separate from the policy."""

    def run(self, policy: Policy) -> tuple[Trace, _Report_co]: ...


@final
@dataclass(frozen=True, slots=True)
class Trial(_Experiment[_Report_co]):
    """Run one seeded trial with a finite decision budget."""

    _simulation: _Simulation[_Report_co]
    _seed: int
    _limit: int

    @override
    def run(self, policy: Policy) -> tuple[Trace, _Report_co]:
        """Return the public trace and the original evaluation separately."""
        policy.reset()
        view = self._simulation.reset(self._seed)
        steps: list[Step] = []
        while not self._simulation.finished():
            if len(steps) >= self._limit:
                raise RuntimeError(_LIMIT)
            decision = policy.step(view)
            steps.append((view, decision))
            view = self._simulation.step(decision)
        return Trace(tuple(steps)), self._simulation.metrics()
