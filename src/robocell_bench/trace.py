"""Replay decisions against the original public measurements."""

from dataclasses import dataclass
from typing import Protocol, final, override

from robocell_core.contracts import Action, Command, Observation, Policy

Decision = Command | Action
Step = tuple[Observation, Decision]


class _Evidence(Protocol):
    """Apply a policy to exactly the recorded observations."""

    def replay(self, policy: Policy) -> tuple[Decision, ...]: ...
    def compare(self, policy: Policy) -> tuple[int, ...]: ...


@final
@dataclass(frozen=True, slots=True)
class Trace(_Evidence):
    """Public evidence at each nonterminal decision."""

    _steps: tuple[Step, ...]

    @override
    def replay(self, policy: Policy) -> tuple[Decision, ...]:
        """Reset a policy and replay only deliveries before each action."""
        policy.reset()
        return tuple(policy.step(view) for view, _ in self._steps)

    @override
    def compare(self, policy: Policy) -> tuple[int, ...]:
        """Locate each changed command or diagnostic by zero-based index."""
        decisions = self.replay(policy)
        return tuple(
            index
            for index, (_, original) in enumerate(self._steps)
            if original != decisions[index]
        )
