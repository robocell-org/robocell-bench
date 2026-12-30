#!/usr/bin/env bash
set -eo pipefail

python -m pip install --no-deps --force-reinstall /wheels/robocell_{core,algorithms}-*.whl
python -m colcon build --packages-up-to robocell_sim
source install/setup.bash
(cd /tmp && python -c '
from importlib.util import find_spec
from robocell_sim import main, panel, approached
assert not any(map(find_spec, ("gymnasium", "robocell_bench", "robocell_lite")))
')
python -m colcon test --packages-up-to robocell_sim
python -m colcon test-result --verbose
python -m pytest -q src docs --junitxml=/results/workshop.xml
python -I /checks/outcome.py /results/workshop.xml
bench=(/wheels/robocell_bench-*.whl)
python -m pip install "${bench[0]}[gym]"
cd /tmp
python -m pytest -q --pyargs robocell_bench_checks.test_environment --junitxml=/results/sim.xml
python -I /checks/outcome.py /results/sim.xml
