#!/usr/bin/env bash
set -euo pipefail

mode=$1
case "$mode" in
    pinned|defaults) ;;
    *) echo "Expected pinned or defaults" >&2; exit 2 ;;
esac
mkdir "$2"
root=$(realpath "$2")
mkdir "$root"/{bundle,sources,results}
bench=$(git rev-parse HEAD)
for name in core algorithms lite sim bench; do
    origin="https://github.com/robocell-org/robocell-$name.git"
    if [[ $mode == defaults ]]; then
        revision=$(git ls-remote --exit-code "$origin" HEAD | cut -f1)
    elif [[ $name == bench ]]; then
        revision=$bench
    else
        revision=$(awk -v name="$name" '$1 == name {print $2}' ci/revisions.tsv)
    fi
    [[ $revision =~ ^[0-9a-f]{40}$ ]]
    printf '%s\t%s\n' "$name" "$revision" | tee -a "$root/bundle/revisions.tsv"
done
while read -r name revision; do
    repo=.
    if [[ $name != bench || $mode == defaults ]]; then
        repo="$root/$name.git"
        git init -q --bare "$repo"
        git -C "$repo" fetch --quiet --depth=1 \
            "https://github.com/robocell-org/robocell-$name.git" "$revision"
        test "$(git -C "$repo" rev-parse FETCH_HEAD)" = "$revision"
    fi
    if [[ $name == sim ]]; then
        git -C "$repo" archive "$revision" -o "$root/bundle/sim.tar"
    else
        source="$root/sources/$name"
        mkdir "$source"
        git -C "$repo" archive "$revision" | tar -xf - -C "$source"
        python -m pip wheel --no-deps --wheel-dir "$root/bundle" "$source"
    fi
done < "$root/bundle/revisions.tsv"
(cd "$root/bundle" && sha256sum ./*.whl sim.tar revisions.tsv > sha256.txt)
