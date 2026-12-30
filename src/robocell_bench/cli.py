"""Compare independent closed-loop trials and replay each policy's decisions."""

import json
import logging
from argparse import ArgumentParser, Namespace
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import EntryPoint, distribution
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from traceback import format_exception_only
from typing import final

from robocell_core.contracts import Policy

from robocell_bench.trace import Trace
from robocell_bench.trial import Trial

_READY = find_spec("robocell_lite") and find_spec("robocell_lite.trial")

if _READY:
    from robocell_lite import contracts, metrics, scenario, trace
    from robocell_lite.trial import opened

if find_spec("robocell_algorithms"):
    from robocell_algorithms.lite import Lite

_Row = dict[str, object]
_BUILTIN = ("Search", "Predictive")


@final
@dataclass(frozen=True, slots=True)
class _Revision:
    """Prefer a recorded Git commit, otherwise fingerprint installed sources."""

    _package: str

    def __call__(self) -> dict[str, str]:
        package = distribution(f"robocell-{self._package}")
        origin = json.loads(package.read_text("direct_url.json") or "{}")
        revision = origin.get("vcs_info", {}).get("commit_id")
        return {
            "version": package.version,
            "revision": revision or _Sources(f"robocell_{self._package}")(),
        }


@final
@dataclass(frozen=True, slots=True)
class _Sources:
    """Identify a wheel or editable install by its loaded Python sources."""

    _name: str

    def __call__(self) -> str:
        spec = find_spec(self._name)
        if not spec or not spec.origin:
            raise ImportError(self._name)
        root = Path(spec.origin).parent
        digest = sha256()
        for source in sorted(root.rglob("*.py")):
            digest.update(source.relative_to(root).as_posix().encode())
            digest.update(sha256(source.read_bytes()).digest())
        return f"sha256:{digest.hexdigest()}"


@final
@dataclass(frozen=True, slots=True)
class _Choice:
    """Create one fresh policy from a trusted name or Python entry point."""

    _name: str
    _marker: str
    _revision: str

    def __call__(self) -> tuple[Policy, _Row, str]:
        if self._name in _BUILTIN:
            predictive = self._name == "Predictive"
            return (
                Lite(self._marker, predictive),
                {
                    "policy": self._name,
                    "marker": self._marker,
                    "predictive": predictive,
                    "profile": "default",
                },
                self._revision,
            )
        entry = EntryPoint(name="policy", value=self._name, group="bench")
        spec = find_spec(entry.module)
        if not entry.attr or not spec or not spec.origin:
            message = f"Expected an importable module:factory for {self._name}"
            raise ValueError(message)
        fingerprint = sha256(Path(spec.origin).read_bytes()).hexdigest()
        return entry.load()(), {"policy": self._name}, f"sha256:{fingerprint}"


@final
@dataclass(frozen=True, slots=True)
class _Case:
    """Keep evaluator records private while persisting one Lite trial."""

    _file: Path
    _seed: int
    _choice: _Choice
    _revision: str

    def __call__(self, folder: Path) -> tuple[_Row, Trace, Policy]:
        folder.mkdir()
        policy, settings, revision = self._choice()
        scene = scenario.load(self._file)
        run = scene()["run"]()
        simulation = opened(scene)
        limit = round(run["duration"] / run["step"])
        public, report = Trial(simulation, self._seed, limit).run(policy)
        recording = simulation.trace(
            settings, trace.Revisions(self._revision, revision)
        )
        return _Evidence(recording, report)(folder), public, policy


@final
@dataclass(frozen=True, slots=True)
class _Evidence:
    """Store the resolved trial and distinguish absent forecasts from errors."""

    _recording: "trace.Trace"
    _report: "metrics.Report"

    def __call__(self, folder: Path) -> _Row:
        recording, report = self._recording, self._report
        scenario.dump(folder / "scenario.yaml", recording()["scenario"])
        trace.write(folder / "trace.json", recording)
        metrics.write(folder / "episodes.csv", report)
        decisions = [event()["data"] for event in recording()["events"]]
        issued = sum(contracts.command(item) for item in decisions)
        supported = sum(
            any(p()["forecasts"] for p in item()["predictions"])
            for item in decisions
            if contracts.diagnostics(item)
        )
        return {
            "settings": recording()["controller"],
            "controller_revision": recording()["revisions"]()["controller"],
            "scenario": f"{folder.name}/scenario.yaml",
            "trace": f"{folder.name}/trace.json",
            "metrics": f"{folder.name}/episodes.csv",
            "verdict": report[2],
            "contacts": report[1],
            "episodes": len(report[0]),
            "decisions": issued,
            "without_forecasts": issued - supported,
        }


@final
@dataclass(frozen=True, slots=True)
class _Matrix:
    """Keep an outcome for each case even when a scenario is invalid."""

    _marker: str
    _simulator: str
    _controller: str

    def __call__(self, folder: Path, path: Path, seed: int, name: str) -> _Row:
        row: _Row = {"input": str(path), "seed": seed, "policy": name}
        try:
            evidence, public, policy = _Case(
                path,
                seed,
                _Choice(name, self._marker, self._controller),
                self._simulator,
            )(folder)
            row.update(evidence)
            row["replay_changes"] = public.compare(policy)
        except Exception as error:
            logging.getLogger(__name__).exception(
                "Comparison failed for %s on %s at seed %d", name, path, seed
            )
            key = "replay_error" if "verdict" in row else "error"
            row[key] = "".join(format_exception_only(error)).strip()
            row.setdefault("verdict", "invalid")
        return row


@final
@dataclass(frozen=True, slots=True)
class _Comparison:
    """Reserve a fresh destination before executing the matrix."""

    _output: Path

    def __call__(self, args: Namespace) -> bool:
        packages = ["core", "bench", "lite"]
        if any(name in _BUILTIN for name in args.policies):
            packages.append("algorithms")
        revisions = {name: _Revision(name)() for name in packages}
        self._output.mkdir(parents=True)
        run = _Matrix(
            args.marker,
            revisions["lite"]["revision"],
            revisions.get("algorithms", {}).get("revision", ""),
        )
        matrix = product(args.scenarios, args.seeds, args.policies)
        runs = [
            run(self._output / f"{index:04d}", *case)
            for index, case in enumerate(matrix, 1)
        ]
        report = {"backend": args.backend, "packages": revisions, "runs": runs}
        (self._output / "manifest.json").write_text(
            json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
            + "\n",
            encoding="utf-8",
        )
        return any(
            row["verdict"] == "invalid"
            or "replay_error" in row
            or row.get("replay_changes")
            for row in runs
        )


@final
@dataclass(frozen=True, slots=True)
class _Arguments:
    """Collect a nonempty matrix with an explicit backend and destination."""

    _backend: str

    def __call__(self, parser: ArgumentParser) -> Namespace:
        parser.add_argument("--backend", choices=[self._backend], required=True)
        parser.add_argument("--scenarios", type=Path, nargs="+", required=True)
        parser.add_argument("--seeds", type=int, nargs="+", required=True)
        parser.add_argument("--policies", nargs="+", required=True)
        parser.add_argument("--output", type=Path, required=True)
        parser.add_argument("--marker", default="blue")
        return parser.parse_args()


def main() -> None:
    """Save a deterministic matrix without replacing existing evidence."""
    parser = ArgumentParser(description=__doc__)
    args = _Arguments("lite")(parser)
    if not _READY:
        parser.error("Install robocell-lite >=0.2.1 to run Lite trials")
    try:
        if _Comparison(args.output)(args):
            parser.exit(
                1, "Invalid trial or replay mismatch in manifest.json\n"
            )
    except (OSError, ImportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
