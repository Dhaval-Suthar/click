#!/usr/bin/env python3
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

root = Path("/task/tests")


def run_suite(list_name: str, report_name: str) -> tuple[int, int]:
    node_ids = json.loads((root / list_name).read_text())
    report = Path("/tmp") / report_name
    report.unlink(missing_ok=True)
    if list_name == "fail_to_pass.json":
        test_paths = [str(root / node_id) for node_id in node_ids]
    else:
        test_paths = []
        for node_id in node_ids:
            test_file, separator, selectors = node_id.partition("::")
            if not test_file.startswith("tests/"):
                test_file = f"tests/{test_file}"
            pytest_path = f"/workspace/click/{test_file}"
            if separator:
                pytest_path = f"{pytest_path}::{selectors}"
            test_paths.append(pytest_path)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            f"--junitxml={report}",
            *test_paths,
        ],
        cwd="/workspace/click",
        check=False,
    )
    if not report.exists():
        raise RuntimeError(f"pytest did not produce a report for {list_name}")

    suite = ET.parse(report).getroot()
    suites = [suite] if suite.tag == "testsuite" else list(suite.findall("testsuite"))
    total = sum(int(item.attrib.get("tests", "0")) for item in suites)
    passed = sum(
        int(item.attrib.get("tests", "0"))
        - int(item.attrib.get("failures", "0"))
        - int(item.attrib.get("errors", "0"))
        - int(item.attrib.get("skipped", "0"))
        for item in suites
    )
    if result.returncode and total == 0:
        raise RuntimeError(f"pytest could not collect tests from {list_name}")
    return passed, total


feature_passed, feature_total = run_suite(
    "fail_to_pass.json", "feature-results.xml"
)
regression_passed, regression_total = run_suite(
    "pass_to_pass.json", "regression-results.xml"
)
if feature_total == 0 or regression_total == 0:
    reward = 0.0
elif regression_passed != regression_total:
    reward = 0.0
else:
    reward = feature_passed / feature_total

reward_path = Path("/logs/verifier/reward.txt")
reward_path.parent.mkdir(parents=True, exist_ok=True)
reward_path.write_text(f"{reward:.6f}\n")
print(f"reward={reward:.6f}")
