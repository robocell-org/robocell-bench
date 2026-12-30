# Verify a coordinated candidate

The [integration workflow](../.github/workflows/integration.yml) runs the
pinned set on push and pull request. Manual dispatch accepts `source=pinned`
or `source=defaults`. In pinned mode [revisions.tsv](revisions.tsv) selects
the four sibling commits and Bench comes from the exact tested checkout.
In defaults mode Git resolves all five remote HEADs before any build. The
workflow and check scripts still come from the dispatch ref. No branch name
is used as evidence of the tested package revision.

To repeat the two jobs from a Bench checkout on Linux, use Python 3.12
with pip and venv, Git, Bash, GNU tools and Docker Compose. GitHub must
serve the selected commits. Each preparation needs a new directory.

```sh
bash -x ci/prepare.sh pinned run
bash -x ci/headless.sh run
bash -x ci/ros.sh run
```

For a separate check of the default branches change `pinned` to `defaults`
and use a different run directory. To update the candidate, replace the
four hashes in the TSV and rerun both jobs. The revision list and SHA-256
file in `run/bundle` identify the four wheels and Sim source archive. A
failed compatibility check is evidence about that selected set. Keep its
diagnostics and rerun after resolving the mismatch.

The first job checks Core alone and then adds Algorithms. A different
environment checks base Lite. A third checks base Bench before adding Gym,
Lite and Algorithms. The two policy trials use the selected Lite dropout
fixture and compare their own commands against replayed observations.
The fork check uses the selected Algorithms test fixture to send a request
through Gym. It checks rejection of an unsupported scan, measured yaw and
truncation. Replay does not establish physical transfer.

The serialized workshop job downloads those exact artifacts and builds
Sim's development image. It uses the workshop's Cyclone DDS middleware
and ROS domain 42. It installs the selected Core and Algorithms
wheels over the image's build-time defaults, builds with colcon, runs the
original workshop suites without Gym and only then adds Bench with Gym.
Both backend jobs run the installed shared checks with an explicit
`RECOVERY_ID`. A missing suite or a report with all cases skipped fails
the job. The evidence artifacts retain commands, revisions, checksums,
CLI output and JUnit results when available, including on failure.

For an offline ROS rerun with an existing compatible `robocell-dev` image,
put the Gym dependency wheels into `run/bundle` and use
`bash -x ci/ros.sh run existing`. This disables container networking and
does not exercise the image build. Hosted jobs always build the image.
