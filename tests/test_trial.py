"""A policy sees deliveries, never trial evidence or a terminal action."""

from dataclasses import dataclass
from typing import final, override

import pytest
from hamcrest import assert_that, equal_to
from robocell_core import contracts as c

from robocell_bench.trial import Trial


@final
@dataclass(frozen=True)
class Tape:
    """A bounded simulator with an evaluator-only outcome."""

    _times: tuple[float, ...]
    _events: list[float]
    _verdict: str

    def reset(self, seed: int) -> c.Observation:
        self._events.clear()
        return self._view()

    def finished(self) -> bool:
        return len(self._events) + 1 == len(self._times)

    def step(self, decision: c.Action | c.Command) -> c.Observation:
        self._events.append(self._times[len(self._events)])
        return self._view()

    def _view(self) -> c.Observation:
        return c.Observation(
            self._times[len(self._events)],
            c.Pose(1.7, 0.3, -0.5),
            c.Map(c.Grid(c.Point(0, 0), 1, 1, 0.3), (-1,)),
            c.Samples((), ()),
        )

    def metrics(self) -> tuple[str, tuple[()]]:
        return self._verdict, ()


@final
@dataclass(frozen=True)
class Timed(c.Policy):
    """Report each decision time alongside an absent forecast."""

    _speed: float

    @override
    def reset(self) -> None:
        pass

    @override
    def step(self, observation: c.Observation) -> c.Action:
        return c.Action(
            c.Command(self._speed, observation()["time"]),
            c.Diagnostics("Hold", "7", ()),
        )


@pytest.mark.parametrize("verdict", ["fail", "invalid"])
def test_scoring_retains_the_original_verdict_and_missing_prediction(
    verdict: str,
) -> None:
    _, report = Trial(Tape((0.0, 0.23), [], verdict), 473, 1).run(Timed(0.13))
    assert_that(report, equal_to((verdict, ())), "The result was rewritten")


def test_replay_never_requests_a_terminal_decision() -> None:
    trial = Trial(Tape((0.0, 0.17, 0.34), [], "pass"), 537, 9)
    trace, _ = trial.run(Timed(0.17))
    assert_that(
        trace.replay(Timed(0.13)),
        equal_to(
            tuple(
                c.Action(c.Command(0.13, time), c.Diagnostics("Hold", "7", ()))
                for time in (0.0, 0.17)
            )
        ),
        "Replay did not preserve the decision times",
    )


def test_comparison_retains_every_disagreement() -> None:
    trial = Trial(Tape((0.0, 0.23, 0.46), [], "fail"), 137, 2)
    trace, _ = trial.run(Timed(0.21))
    assert_that(
        (trace.compare(Timed(0.21)), trace.compare(Timed(-0.15))),
        equal_to(((), (0, 1))),
        "Comparison did not identify every changed decision",
    )


def test_an_incomplete_trial_cannot_produce_a_score() -> None:
    trial = Trial(Tape((0.0, 0.23, 0.46), [], "pass"), 281, 1)
    with pytest.raises(RuntimeError, match="limit"):
        trial.run(Timed(0.18))
