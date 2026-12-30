# RoboCell Bench

Bench owns Recovery-v0 and runs policy trials against public observations.
Install Python 3.12 or later and the matching RoboCell Core 0.1.1 wheel first.
From this checkout, install with `python -m pip install .`. The base package
uses NumPy and Core. Only the optional `gym` extra requires Gymnasium.

## Recovery-v0

Create `robocell_bench.play.Episode(plant)` with a Core `episode.Plant`.
Reset with a seed and an options dictionary. Reset and step return the next
episode alongside their results. Keep that state until the next decision.
Close the episode to release the plant. For Gymnasium, install
`python -m pip install '.[gym]'` and use the registered adapter in the selected
backend. Each adapter supplies its own plant to `environment.Recovery`.

| Backend | RECOVERY_ID |
| --- | --- |
| Lite | `robocell_lite.environment:RoboCellLite-Recovery-v0` |
| ROS 2 and MuJoCo | `robocell_sim.environment:RoboCell-Recovery-v0` |

With the corresponding backend installed and configured, run the common
client from this checkout.

```sh
export RECOVERY_ID=robocell_lite.environment:RoboCellLite-Recovery-v0
python examples/recovery.py "$RECOVERY_ID"
python examples/recovery.py "$RECOVERY_ID" --limit 32
python examples/recovery.py "$RECOVERY_ID" --swap
```

The nominal robot starts at (0, 0) facing +x with positive yaw toward +y.
Marker 0 starts at (2, 0), travels along +y at 0.25 m/s for 3.2 s, reverses
for 3.2 s and stops. With `swap=True`, it displays ID 1 from 3.2 s.
The corner runs from (−1, 0.24) through (1, 0.24) to (1, 2) in metres.
The initially unknown grid starts at (−4, −4) and contains 80 by 80 cells
of 0.1 m. Rows increase along +y. The camera samples at 5 Hz starting
at reset. Each 0.1 s decision requests a float32 pair bounded by ±0.22 m/s
forward and ±0.8 rad/s yaw. Invalid commands and options raise ValueError
before the plant advances. Step before reset or after completion raises
RuntimeError.

Pass `robocell_bench.play.LIMITS` to the Predictive strategy when planning
scans for Recovery-v0. Its angular acceleration of 2 rad/s² matches the
Lite corner fixture. It is a planning assumption for this profile, not
a measurement of another robot. The validator checks requested velocities
before each step. Physical scan completion requires measured yaw.

The policy receives only time, estimated pose, observed map, frame status,
capture age, marker ID and detected position. Frame codes 0, 1 and 2 mean no
delivery, sampled miss and detection. After seeing ID 0, two consecutive
sampled misses of that ID establish loss. Its return earns one reward once.
Following requires a later fresh same-ID sighting and at least 0.003 m
of progress toward the measured reacquisition point. A miss or another ID
resets the point. Following terminates the trial, otherwise the step limit
(1 to 80, default 80) truncates it. The two plants differ in dynamics,
localization and sensing. Matching interfaces do not establish physical
equivalence.

## Compare policies on Lite

Install Bench and the matching wheels for Lite 0.2.1 and Algorithms 0.1.1.
Only this command needs Lite. Search and Predictive require Algorithms.
From this checkout, set `LITE` to a Lite checkout containing YAML fixtures.
Use a fresh destination for each comparison.

```sh
python -m robocell_bench.cli --backend lite \
  --scenarios "$LITE/scenarios/dropout.yaml" "$LITE/scenarios/bend.yaml" \
  --seeds 284 285 --policies Search Predictive examples.stationary:Stationary \
  --marker blue --output comparison
```

The installed `robocell-bench` command accepts the same arguments. A custom
policy is a trusted importable `module:factory`. Bench calls the factory
without arguments for each trial. The [example](examples/stationary.py)
uses only Core. Install your policy package or run the module command
from a directory containing it. These factories run in the current Python
process. Record any custom configuration and external dependencies separately.
`--marker` selects the built-in policies' target and defaults to blue.

Every scenario, seed and policy combination starts a fresh closed-loop
trial. Both policy and plant reset before the first observation. Afterward
the policy resets again to replay exactly the same observations. The
`replay_changes` list contains differing decision indices, starting at zero.
This replay checks repeatability within a run. It cannot establish physical
transfer or show how a different policy would change the environment.

`manifest.json` records versions, Git revisions where available and source
fingerprints otherwise. A custom factory fingerprint covers its defining
module. Each run records the selected settings, verdict, contact count,
episode count, decision count and number of decisions without any forecast.
Each numbered directory holds resolved YAML including the seed, a private
v1 trace and an episode CSV. Missing forecast errors stay blank. Use CSV
coverage for the fraction of loss intervals with a supported estimate.
Keep private artifacts with the evaluator.

A failed recovery or unscored scenario remains a valid result. Invalid
trials and mismatched replays make the command exit nonzero after recording
the matrix. Invalid inputs retain their original path and diagnostic when
no recording could be produced. Existing output directories are rejected.

## Replay a policy without Gymnasium

A compatible simulator exposes `reset(seed)`, `finished()`, `step(decision)`
and `metrics()`. Supply a Core policy and a decision budget large enough
for the scenario. The following example uses a configured simulator and
two policies from the application composition.

```python
from robocell_bench.trial import Trial

trace, report = Trial(simulation, 284, 2000).run(policy)
changes = trace.compare(alternative)
replayed = trace.replay(policy)
```

The in-memory trace records each nonterminal observation and decision.
Replay resets the policy and supplies the same observations. Comparison
returns zero-based indices where commands or diagnostics differ.
A replay cannot predict the closed-loop consequences of a different command.
Run another trial for that comparison. Exceeding the budget raises RuntimeError
before scoring. The evaluator's report passes through unchanged, including
failed and invalid trials and missing predictions. Lite owns its private
version 1 event codec, persistent trial artifacts and model-specific metrics.
Record the scenario, seed, policy settings and revisions with saved results.

## Verification

Run the following checks after installing Core, Lite and Algorithms. The audit uses NumPy 2.5.5
because strict mypy 2.4 timed out with 2.6.0. With no RECOVERY_ID the
backend suite skips and the injected plant still exercises the Gym interface.

```sh
python -m pip install '.[dev,gym]' numpy==2.5.5
python -m pytest
ruff check .
ruff format --check .
mypy --strict src tests examples verification
python -m pytest --eo -o required_plugins=pytest-eo==0.7.0 -o python_files= -q --tb=short
python -m build
```

Run `python -m pytest tests/test_environment.py` with each registered ID
above in the respective environment. Use the existing ROS overlay for Sim.
The same wheel ships an optional client and suite under
`robocell_bench_checks`. Their dependencies stay in the Gymnasium and
development extras. From outside a source checkout, set `RECOVERY_ID`
and run the installed client and all 30 shared assertions.

```sh
python -m robocell_bench_checks.client "$RECOVERY_ID" --limit 32
python -m pytest -q --pyargs robocell_bench_checks.test_environment
```

The standalone suite requires an explicit ID. It exercises registration,
the Gymnasium checker, repeatability, missing frames, wrong identity, loss,
reward, timeout and reset. The three CSV checks launch the installed client
with default arguments, a 32-step limit and an identity swap. Backend
tests import `TestRecovery` and supply an `identifier` fixture. The injected
plant check remains local to Bench and needs no simulator.

## Provenance

The task, Gymnasium adapter, common client, boundary and environment tests
derive from [RoboCell Sim at cf34c64](https://github.com/robocell-org/robocell-sim/tree/cf34c64e539e5fe407fe1735e0603d92ac1a093c)
under the [Apache License 2.0](LICENSE). Bench imports the plant contract
from Core, injects a backend, leaves registration to each simulator and
selects external tests by RECOVERY_ID. The corresponding
[Lite revision](https://github.com/robocell-org/robocell-lite/tree/d1c11520487fbbf4fc8eba9762d60e4bed7da8e1)
provided independent parity evidence.
