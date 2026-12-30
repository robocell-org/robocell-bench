"""Exercise the installed backend suite and a registration-free plant."""

import os
from typing import TYPE_CHECKING

import pytest
from hamcrest import assert_that, equal_to

if TYPE_CHECKING or pytest.importorskip("gymnasium"):
    import numpy as np
    from gymnasium.utils.env_checker import check_env
    from robocell_bench_checks.test_environment import TestRecovery

__all__ = ["TestRecovery"]


@pytest.fixture
def identifier() -> str:
    if "RECOVERY_ID" not in os.environ:
        pytest.skip("Set RECOVERY_ID to exercise a registered backend")
    return os.environ["RECOVERY_ID"]


def test_a_backend_can_supply_a_plant_without_registering_it() -> None:
    from robocell_bench.environment import Recovery as Task
    from tests.test_play import Tape

    with Task(Tape(iter([()] * 10))) as trial:
        check_env(trial)
        trial.reset(seed=571, options={"limit": 1})
        assert_that(
            trial.step(np.zeros(2, np.float32))[1:4],
            equal_to((0, False, True)),
            "A single tick did not respect the requested horizon",
        )
