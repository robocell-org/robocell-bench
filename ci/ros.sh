#!/usr/bin/env bash
set -euo pipefail

ci=$(realpath "$(dirname "$0")")
cd "$1"
(cd bundle && sha256sum --check sha256.txt && cat revisions.tsv)
mkdir sim
mkdir -p results
tar -xf bundle/sim.tar -C sim
options=()
case ${2:-build} in
    build) (cd sim && docker compose build dev) ;;
    existing) options=(--network none -e PIP_NO_INDEX=1 -e PIP_FIND_LINKS=/wheels) ;;
    *) echo "Expected build or existing" >&2; exit 2 ;;
esac
docker run --rm -u root "${options[@]}" -e MUJOCO_GL=egl \
    -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp -e ROS_DOMAIN_ID=42 \
    -e RECOVERY_ID=robocell_sim.environment:RoboCell-Recovery-v0 \
    -v "$PWD/sim:/ws" -v "$PWD/bundle:/wheels:ro" \
    -v "$PWD/results:/results" -v "$ci:/checks:ro" \
    robocell-dev bash -ex /checks/workshop.sh
