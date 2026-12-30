#!/usr/bin/env bash
set -euo pipefail

ci=$(realpath "$(dirname "$0")")
cd "$1"
root=$PWD
(cd bundle && sha256sum --check sha256.txt && cat revisions.tsv)
core=(bundle/robocell_core-*.whl)
algorithms=(bundle/robocell_algorithms-*.whl)
lite=(bundle/robocell_lite-*.whl)
bench=(bundle/robocell_bench-*.whl)

python -m venv portable
portable/bin/python -m pip install "${core[@]}"
portable/bin/python -I -c 'from robocell_core import contracts, limits, episode'
portable/bin/python -m pip install "${algorithms[@]}"
portable/bin/python -m pip check
portable/bin/python -I -c '
from importlib.util import find_spec
from robocell_algorithms.lite import Lite
assert not any(map(find_spec, ("robocell_lite", "robocell_bench", "rclpy", "mujoco", "cv2")))
for predictive in (True, False):
    Lite("blue", predictive).reset()
'

python -m venv lite
lite/bin/python -m pip install "${core[@]}" "${lite[@]}"
lite/bin/python -m pip check
lite/bin/python -I -c '
from importlib.util import find_spec
from robocell_lite.trial import opened
from robocell_lite.scenario import load
assert not any(map(find_spec, ("robocell_bench", "robocell_algorithms", "gymnasium", "rclpy", "mujoco")))
assert opened(load("sources/lite/scenarios/dropout.yaml")).reset(284)()["time"] == 0
'

python -m venv comparison
python="$root/comparison/bin/python"
"$python" -m pip install "${core[@]}" "${bench[@]}"
"$python" -I -c '
from importlib.util import find_spec
from robocell_bench import play, trial, trace, cli
assert not any(map(find_spec, ("gymnasium", "pytest", "robocell_lite", "robocell_algorithms")))
'
"$python" -m pip install "${algorithms[@]}" "${lite[@]}" "${bench[0]}[gym]" PyHamcrest pytest
"$python" -m pip check
"$python" -I -m robocell_bench.cli --backend lite --scenarios sources/lite/scenarios/dropout.yaml \
    --seeds 284 --policies Search Predictive --output results/comparison
"$python" -I -c '
import json
from pathlib import Path
rows = json.loads(Path("results/comparison/manifest.json").read_text())["runs"]
assert [r["policy"] for r in rows] == ["Search", "Predictive"]
assert all(r["decisions"] == 40 and r["replay_changes"] == [] for r in rows)
'
export RECOVERY_ID=robocell_lite.environment:RoboCellLite-Recovery-v0
"$python" -I "$ci/fork.py"
"$python" -I -m pytest -q --pyargs robocell_bench_checks.test_environment --junitxml=results/lite.xml
"$python" -I "$ci/outcome.py" results/lite.xml
