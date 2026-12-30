"""Forward the Algorithms fork fixture to an actual Lite Gym episode."""

import os
import runpy

import gymnasium as gym
import numpy as np
import pytest
from robocell_algorithms.lite import Strategy

from robocell_bench.play import LIMITS

fixture = runpy.run_path("sources/algorithms/tests/test_lite.py")
floor = fixture["corridor"](fork=True)
view = fixture["tick"](1.0, floor)
original = fixture["loss"](floor).step(view)()["command"]()
policy = fixture["loss"](floor, predictive=Strategy("Predictive", LIMITS))
command = policy.step(view)()["command"]()
assert original == {"linear": 0, "angular": 1}
assert command == {"linear": 0, "angular": 0.8}
with gym.make(os.environ["RECOVERY_ID"]) as episode:
    episode.reset(seed=284, options={"limit": 1})
    with pytest.raises(ValueError, match="bounded float32"):
        episode.step(
            np.array([original["linear"], original["angular"]], np.float32)
        )
    samples, _reward, terminated, truncated, _info = episode.step(
        np.array([command["linear"], command["angular"]], np.float32)
    )
    assert truncated and not terminated and samples["time"][0] > 0
    assert 0 < samples["pose"][2] < 0.08
