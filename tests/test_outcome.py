"""A skipped backend suite must never count as a successful integration."""

import subprocess
import sys
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to


@pytest.mark.parametrize(
    ("case", "status"),
    [
        ("", 1),
        ("<testcase><skipped/></testcase>", 1),
        ("<testcase><failure/></testcase>", 1),
        ("<testcase><error/></testcase>", 1),
        ("<testcase/><testcase><skipped/></testcase>", 0),
    ],
)
def test_integration_requires_a_real_passing_case(
    tmp_path: Path, case: str, status: int
) -> None:
    report = tmp_path / "report.xml"
    report.write_text(f"<testsuites><testsuite>{case}</testsuite></testsuites>")
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            Path(__file__).parents[1] / "ci/outcome.py",
            report,
        ],
        check=False,
        capture_output=True,
        timeout=10,
    )
    assert_that(
        result.returncode,
        equal_to(status),
        "The CI guard misclassified an empty, skipped or failing suite",
    )
