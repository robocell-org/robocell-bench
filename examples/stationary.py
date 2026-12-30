"""Supply a Core policy to the Bench CLI without simulator imports."""

from dataclasses import dataclass, field
from functools import partial
from typing import final, override

from robocell_core.contracts import Command, Observation, Policy


@final
@dataclass(frozen=True)
class Stationary(Policy):
    """Hold position for the entire trial."""

    _command: Command = field(default_factory=partial(Command, 0, 0))

    @override
    def reset(self) -> None:
        pass

    @override
    def step(self, observation: Observation) -> Command:
        return self._command
