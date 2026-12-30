"""One independent trial per scenario, seed and policy."""

import json
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from typing import final, override

import pytest
from hamcrest import assert_that, equal_to
from robocell_core.contracts import Command, Observation, Policy


@pytest.fixture
def scenes(tmp_path: Path) -> list[str]:
    pytest.importorskip("robocell_lite.trial")
    files = []
    for gap in (0.2, 0.3):
        path = tmp_path / f"gap-{gap}.yaml"
        path.write_text(
            f"""version: 1
run:
  step: 0.1
  duration: 0.6
  seed: 127
  experiment:
    dropouts: [{{start: {gap}, end: 0.5}}]
scene:
  grid: {{origin: {{x: -1, y: -1}}, width: 40, height: 20, resolution: 0.1}}
  walls: []
  robot:
    pose: {{x: 0, y: 0, yaw: 0}}
    radius: 0.2
    linear: {{speed: 1, acceleration: 1, braking: 2}}
    angular: {{speed: 2, acceleration: 3, braking: 4}}
  target:
    pose: {{x: 1, y: 0, yaw: 0}}
    marker: {{id: blue, yaw: 3.14, fov: 6.28}}
    script: []
camera:
  mount: {{x: 0, y: 0, yaw: 0}}
  optics: {{fov: 2.8, minimum: 0.1, maximum: 3, rays: 5}}
  detection: {{rate: 10}}
  depth: {{rate: 5}}
""",
            encoding="utf-8",
        )
        files.append(str(path))
    return files


def run(
    output: Path, scenes: list[str], *policies: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "robocell_bench.cli",
            "--backend",
            "lite",
            "--scenarios",
            *scenes,
            "--seeds",
            "317",
            "--policies",
            *policies,
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def evidence(folder: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(folder): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_both_strategies_reproduce_every_artifact(
    tmp_path: Path, scenes: list[str]
) -> None:
    pytest.importorskip("robocell_algorithms")
    left, right = tmp_path / "left", tmp_path / "right"
    for folder in left, right:
        run(folder, scenes, "Search", "Predictive").check_returncode()
    rows = json.loads((left / "manifest.json").read_text())["runs"]
    assert_that(
        (
            len(rows),
            {r["policy"] for r in rows},
            {r["seed"] for r in rows},
            {r["verdict"] for r in rows},
            {r["without_forecasts"] for r in rows},
            [r for r in rows if r["replay_changes"]],
            evidence(left),
        ),
        equal_to(
            (
                4,
                {"Search", "Predictive"},
                {317},
                {"unscored"},
                {6},
                [],
                evidence(right),
            )
        ),
        "An independent run lost evidence or replayed different decisions",
    )


def test_a_custom_policy_cannot_overwrite_saved_trials(
    tmp_path: Path, scenes: list[str]
) -> None:
    folder = tmp_path / "output"
    run(folder, scenes, "examples.stationary:Stationary").check_returncode()
    before = evidence(folder)
    again = run(folder, scenes, "examples.stationary:Stationary")
    assert_that(
        (again.returncode != 0, evidence(folder)),
        equal_to((True, before)),
        "An existing comparison was overwritten",
    )


def test_an_invalid_scene_does_not_hide_the_next_trial(
    tmp_path: Path, scenes: list[str]
) -> None:
    folder = tmp_path / "matrix"
    Path(scenes[0]).write_text("version: 548")
    result = run(folder, scenes, "examples.stationary:Stationary")
    invalid, valid = json.loads((folder / "manifest.json").read_text())["runs"]
    record = json.loads((folder / valid["trace"]).read_text())
    assert_that(
        (
            result.returncode != 0,
            invalid["verdict"],
            valid["verdict"],
            record["version"],
            record["scenario"]["run"]["seed"],
        ),
        equal_to((True, "invalid", "unscored", 1, 317)),
        "Invalid inputs hid a valid trial or its resolved seed",
    )


def test_a_missing_backend_keeps_the_output_available(tmp_path: Path) -> None:
    if find_spec("robocell_lite") and find_spec("robocell_lite.trial"):
        pytest.skip("This test needs a base installation")
    folder = tmp_path / "report"
    result = run(folder, ["scene.yaml"], "Search")
    assert_that(
        (result.returncode, "robocell-lite" in result.stderr, folder.exists()),
        equal_to((2, True, False)),
        "An unavailable backend obscured the dependency or created files",
    )


def test_a_broken_policy_cannot_hide_a_later_trial(
    tmp_path: Path, scenes: list[str]
) -> None:
    folder = tmp_path / "broken"
    result = run(
        folder,
        scenes[:1],
        "tests.test_cli:broken",
        "examples.stationary:Stationary",
    )
    invalid, valid = json.loads((folder / "manifest.json").read_text())["runs"]
    assert_that(
        (
            result.returncode,
            invalid["verdict"],
            invalid["error"],
            valid["verdict"],
        ),
        equal_to((1, "invalid", "KeyError: 'vision'", "unscored")),
        "A policy error lost the diagnostic or stopped the comparison",
    )


def broken() -> None:
    raise KeyError("vision")


@final
@dataclass(frozen=True)
class Once(Policy):
    """Fail on the second reset after a successful closed-loop trial."""

    _runs: Iterator[int] = field(default_factory=lambda: iter([1]))

    @override
    def reset(self) -> None:
        next(self._runs)

    @override
    def step(self, observation: Observation) -> Command:
        return Command(0, 0)


def test_a_failed_replay_cannot_erase_the_original_outcome(
    tmp_path: Path, scenes: list[str]
) -> None:
    folder = tmp_path / "replay"
    result = run(folder, scenes[:1], "tests.test_cli:Once")
    (row,) = json.loads((folder / "manifest.json").read_text())["runs"]
    assert_that(
        (
            result.returncode,
            row["verdict"],
            row["replay_error"],
            (folder / row["trace"]).exists(),
        ),
        equal_to((1, "unscored", "StopIteration", True)),
        "Replay failure hid the original closed-loop verdict or evidence",
    )
