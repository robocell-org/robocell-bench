"""Loss and reacquisition from the same delivered measurements."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import final, override

import numpy as np
import pytest
from hamcrest import assert_that, equal_to
from robocell_core.episode import Frame, Plant, Reading

from robocell_bench.play import Episode


@final
@dataclass(frozen=True)
class Tape(Plant):
    """Provide one recorded sequence with no access to the world."""

    _frames: Iterator[Frame]

    @override
    def reset(self, seed: int, *, swap: bool) -> Reading:
        return 0, (0, 0, 0), (-1,) * 6400, (0, (0, 1, 0))

    @override
    def step(self, linear: float, angular: float) -> Reading:
        frame = next(self._frames)
        time = frame[0] if frame else 0.3
        return time, (time / 10, 0, 0), (-1,) * 6400, frame

    @override
    def close(self) -> None:
        pass


def test_recovery_is_rewarded_once_and_requires_fresh_progress() -> None:
    frames: tuple[Frame, ...] = (
        (0.2, ()),
        (),
        (0.4, ()),
        (0.6, (0, 1, 0)),
        (0.8, (1, 1, 0)),
        (1.0, (0, 1, 0)),
        (1.2, (0, 1, 0)),
    )
    trial, _, _ = Episode(Tape(iter(frames))).reset(437, {"limit": 7})
    events = []
    for _ in frames:
        trial, (view, reward, done, end, info) = trial.step(
            np.array([0.097, 0], np.float32)
        )
        events.append((view["frame"][0], info["lost"], reward, done, end))
    assert_that(
        events,
        equal_to(
            [
                (1, False, 0, False, False),
                (0, False, 0, False, False),
                (1, True, 0, False, False),
                (2, True, 1, False, False),
                (2, True, 0, False, False),
                (2, True, 0, False, False),
                (2, True, 0, True, False),
            ]
        ),
        "A missing frame, changed marker or repeated sighting broke recovery",
    )


def test_truncation_requires_a_new_reset() -> None:
    trial, _, _ = Episode(Tape(iter([()]))).reset(137, {"limit": 1})
    trial, _ = trial.step(np.zeros(2, np.float32))
    with pytest.raises(RuntimeError, match="Reset"):
        trial.step(np.zeros(2, np.float32))


def test_a_rejected_action_cannot_consume_the_next_delivery() -> None:
    trial, _, _ = Episode(Tape(iter([(0.2, ())]))).reset(634, {})
    with pytest.raises(ValueError, match="velocities"):
        trial.step(np.array([np.nan, 0], np.float32))
    _, result = trial.step(np.zeros(2, np.float32))
    assert_that(result[0]["frame"][0], equal_to(1), "The miss was lost")


def test_a_scan_requires_the_recovery_motion_profile() -> None:
    from robocell_bench.play import LIMITS

    trial, _, _ = Episode(Tape(iter([(0.2, ())]))).reset(472, {})
    with pytest.raises(ValueError, match="velocities"):
        trial.step(np.array([0, 1], np.float32))
    _, result = trial.step(np.array([0, LIMITS()["angular"]], np.float32))
    assert_that(
        (result[0]["frame"][0], LIMITS()),
        equal_to((1, {"linear": 0.22, "angular": 0.8, "acceleration": 2.0})),
        "An incompatible scan advanced the plant or changed the profile",
    )
