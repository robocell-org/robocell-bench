"""Fail a required CI suite when it ran no passing test."""

import sys
from xml.etree import ElementTree

cases = ElementTree.parse(sys.argv[1]).findall(".//testcase")
passed = sum(case.find("skipped") is None for case in cases)
if not passed or any(
    case.find("failure") is not None or case.find("error") is not None
    for case in cases
):
    sys.exit(f"Required checks failed or all skipped in {sys.argv[1]}")
print(f"{passed} passed from {len(cases)} cases in {sys.argv[1]}")
