#!/usr/bin/env python3
"""Build and validate Harbor task packages for the Click task factory prototype.

Each recipe directory supplies an instruction, oracle patch, tests, and a
``recipe.toml`` manifest. This script performs deterministic packaging and
checks that the base commit and task assets are present; it does not invent or
rewrite task requirements.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

EXPECTED_RECIPE_COUNT = 5
REQUIRED_FILES = (
    "instruction.md",
    "solution/solution.patch",
    "tests/fail_to_pass.json",
    "tests/pass_to_pass.json",
)


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        text=True,
        capture_output=True,
    )
    return result.stdout.strip()


def require_base_commit(repo: Path, requested: str) -> str:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", requested):
        raise ValueError("base commit must be a full 40-character Git hash")

    resolved = run_git(repo, "rev-parse", f"{requested}^{{commit}}")
    if resolved.lower() != requested.lower():
        raise ValueError(f"base commit resolved unexpectedly: {resolved}")

    origin = run_git(repo, "remote", "get-url", "origin")
    if not re.search(
        r"(github\.com[:/]pallets/click(?:\.git)?|pallets/click)", origin
    ):
        raise ValueError(f"expected pallets/click as origin, found {origin!r}")

    return resolved


def validate_solution_patch(repo: Path, base_commit: str, patch_path: Path) -> None:
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", base_commit],
        check=True,
        capture_output=True,
    ).stdout
    with tempfile.TemporaryDirectory(prefix="click-task-base-") as temporary:
        base_tree = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as source:
            source.extractall(base_tree)
        result = subprocess.run(
            ["git", "apply", "--check", str(patch_path)],
            cwd=base_tree,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise ValueError(
                f"{patch_path}: patch does not apply to {base_commit}: "
                f"{result.stderr.strip()}"
            )


def validate_test_node_id(node_id: str, source: str, recipe_path: Path) -> None:
    parts = node_id.split("::")
    if len(parts) < 2:
        raise ValueError(
            f"{recipe_path}: test node ID needs a test function: {node_id}"
        )

    test_name = parts[-1].split("[", maxsplit=1)[0]
    tree = ast.parse(source)
    if not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == test_name
        for node in ast.walk(tree)
    ):
        raise ValueError(f"{recipe_path}: test function is not defined: {node_id}")


def load_recipes(
    recipes_dir: Path,
    repo: Path | None = None,
    base_commit: str | None = None,
) -> list[tuple[Path, dict[str, object]]]:
    recipe_paths = sorted(path for path in recipes_dir.iterdir() if path.is_dir())
    if len(recipe_paths) != EXPECTED_RECIPE_COUNT:
        raise ValueError(
            f"expected exactly {EXPECTED_RECIPE_COUNT} recipe directories, "
            f"found {len(recipe_paths)}"
        )

    recipes = []
    seen_ids: set[str] = set()
    seen_signatures: set[str] = set()
    base_test_sources: dict[str, str] = {}

    for path in recipe_paths:
        manifest_path = path / "recipe.toml"
        if not manifest_path.is_file():
            raise ValueError(f"{path}: missing recipe.toml")

        with manifest_path.open("rb") as file:
            manifest = tomllib.load(file)

        task_id = manifest.get("id")
        title = manifest.get("title")
        summary = manifest.get("summary")
        category = manifest.get("category", "programming")
        tags = manifest.get("tags", [])
        variation = manifest.get("variation_signature")

        if not isinstance(task_id, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*", task_id
        ):
            raise ValueError(
                f"{manifest_path}: id must be a lowercase kebab-case string"
            )
        if task_id in seen_ids:
            raise ValueError(f"duplicate recipe id: {task_id}")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{manifest_path}: title is required")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError(f"{manifest_path}: summary is required")
        if not (path / "solution/solution.patch").stat().st_size:
            raise ValueError(f"{path}: solution.patch must not be empty")
        if not (path / "instruction.md").stat().st_size:
            raise ValueError(f"{path}: instruction.md must not be empty")
        if not isinstance(variation, str) or len(variation.strip()) < 20:
            raise ValueError(
                f"{manifest_path}: variation_signature must explain the behavior "
                "difference (at least 20 characters)"
            )
        if variation in seen_signatures:
            raise ValueError(f"{manifest_path}: duplicate task variation signature")
        if not isinstance(category, str) or not isinstance(tags, list) or not all(
            isinstance(tag, str) for tag in tags
        ):
            raise ValueError(f"{manifest_path}: category/tags have invalid types")

        missing = [name for name in REQUIRED_FILES if not (path / name).is_file()]
        if missing:
            raise ValueError(f"{path}: missing required assets: {', '.join(missing)}")

        fail_to_pass = json.loads((path / "tests/fail_to_pass.json").read_text())
        pass_to_pass = json.loads((path / "tests/pass_to_pass.json").read_text())
        if not isinstance(fail_to_pass, list) or not fail_to_pass:
            raise ValueError(f"{path}: fail_to_pass.json must be a non-empty JSON list")
        if not isinstance(pass_to_pass, list) or not pass_to_pass:
            raise ValueError(f"{path}: pass_to_pass.json must be a non-empty JSON list")
        if not all(
            isinstance(item, str) and item for item in fail_to_pass + pass_to_pass
        ):
            raise ValueError(f"{path}: test node IDs must be non-empty strings")
        for node_id in fail_to_pass:
            test_file = node_id.split("::", maxsplit=1)[0]
            if Path(test_file).is_absolute() or ".." in Path(test_file).parts:
                raise ValueError(f"{path}: test node ID escapes the tests directory")
            feature_path = path / "tests" / test_file
            if not feature_path.is_file():
                raise ValueError(
                    f"{path}: feature test node ID references missing {test_file}"
                )
            validate_test_node_id(node_id, feature_path.read_text(), path)
        for node_id in pass_to_pass:
            test_file = node_id.split("::", maxsplit=1)[0]
            test_path = Path(test_file)
            if test_path.is_absolute() or ".." in test_path.parts:
                raise ValueError(f"{path}: test node ID escapes the repository")
            if repo is not None and base_commit is not None:
                repository_path = (
                    test_file
                    if test_file.startswith("tests/")
                    else f"tests/{test_file}"
                )
                if repository_path not in base_test_sources:
                    try:
                        base_test_sources[repository_path] = run_git(
                            repo, "show", f"{base_commit}:{repository_path}"
                        )
                    except subprocess.CalledProcessError as error:
                        raise ValueError(
                            f"{path}: regression test file is absent at base: "
                            f"{repository_path}"
                        ) from error
                regression_source = base_test_sources[repository_path]
            else:
                regression_path = path / "tests" / test_file
                if not regression_path.is_file():
                    raise ValueError(
                        f"{path}: regression test file is not available: {test_file}"
                    )
                regression_source = regression_path.read_text()
            validate_test_node_id(node_id, regression_source, path)
        if set(fail_to_pass) & set(pass_to_pass):
            raise ValueError(
                f"{path}: feature and regression test lists must not overlap"
            )

        seen_ids.add(task_id)
        seen_signatures.add(variation)
        recipes.append((path, manifest))

    return recipes


def task_toml(manifest: dict[str, object], base_commit: str) -> str:
    task_id = str(manifest["id"])
    tags = json.dumps(manifest.get("tags", []), ensure_ascii=False)
    category = json.dumps(str(manifest.get("category", "programming")))
    title = json.dumps(str(manifest["title"]))
    summary = json.dumps(str(manifest["summary"]))
    variation = json.dumps(str(manifest["variation_signature"]))
    return (
        'version = "1.0"\n'
        f'base_commit = "{base_commit}"\n'
        'repository = "https://github.com/pallets/click"\n'
        'license = "BSD-3-Clause"\n\n'
        "[metadata]\n"
        f'name = {title}\n'
        f'summary = {summary}\n'
        f'variation_signature = {variation}\n'
        f'category = {category}\n'
        f'tags = {tags}\n'
        'track = "coding-task-factory"\n'
        f'task_id = {json.dumps(task_id)}\n\n'
        "[environment]\n"
        'network_mode = "no-network"\n'
        'workdir = "/workspace/click"\n'
        'build_timeout_sec = 900\n\n'
        "[verifier]\n"
        "timeout_sec = 600\n"
    )


def test_runner() -> str:
    return '''#!/usr/bin/env python3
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
reward_path.write_text(f"{reward:.6f}\\n")
print(f"reward={reward:.6f}")
'''


def dockerfile(base_commit: str) -> str:
    return f'''FROM python:3.12-slim

RUN apt-get update \\
    && apt-get install -y --no-install-recommends git \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
RUN git clone https://github.com/pallets/click.git /workspace/click \\
    && git -C /workspace/click checkout --detach {base_commit} \\
    && python -m pip install --no-cache-dir pytest \\
    && python -m pip install --no-cache-dir -e /workspace/click

COPY tests /task/tests
WORKDIR /workspace/click
'''


def build(repo: Path, base_commit: str, recipes_dir: Path, output_dir: Path) -> None:
    resolved_base = require_base_commit(repo, base_commit)
    recipes = load_recipes(recipes_dir, repo, resolved_base)
    for recipe_path, _manifest in recipes:
        validate_solution_patch(
            repo, resolved_base, recipe_path / "solution/solution.patch"
        )
    task_dirs = [output_dir / str(manifest["id"]) for _, manifest in recipes]
    conflicts = [path for path in task_dirs if path.exists()]
    if conflicts:
        raise FileExistsError(
            "refusing to overwrite existing task directories: "
            + ", ".join(str(path) for path in conflicts)
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    for (recipe_path, manifest), task_dir in zip(recipes, task_dirs, strict=True):
        task_dir.mkdir(parents=True)
        shutil.copy2(recipe_path / "instruction.md", task_dir / "instruction.md")
        shutil.copytree(recipe_path / "solution", task_dir / "solution")
        shutil.copytree(recipe_path / "tests", task_dir / "tests")
        (task_dir / "tests/test.sh").write_text(test_runner())
        (task_dir / "tests/test.sh").chmod(0o755)
        (task_dir / "environment").mkdir()
        (task_dir / "environment/Dockerfile").write_text(dockerfile(resolved_base))
        (task_dir / "task.toml").write_text(task_toml(manifest, resolved_base))

    print(f"Packaged {len(recipes)} tasks from pallets/click@{resolved_base}")
    print(f"Output: {output_dir.resolve()}")


def validate(repo: Path, base_commit: str, recipes_dir: Path) -> None:
    resolved_base = require_base_commit(repo, base_commit)
    recipes = load_recipes(recipes_dir, repo, resolved_base)
    for path, _manifest in recipes:
        validate_solution_patch(
            repo, resolved_base, path / "solution/solution.patch"
        )
    print(
        f"Validated {len(recipes)} distinct recipes for "
        f"pallets/click@{resolved_base}"
    )
    for path, manifest in recipes:
        print(f"- {manifest['id']}: {manifest['title']} ({path})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("validate", "build"))
    parser.add_argument(
        "--repo", type=Path, required=True, help="local Click Git clone"
    )
    parser.add_argument("--base-commit", required=True, help="full 40-character commit")
    parser.add_argument(
        "--recipes",
        type=Path,
        required=True,
        help="directory containing exactly five recipes",
    )
    parser.add_argument(
        "--output", type=Path, help="package output directory (build only)"
    )
    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            validate(args.repo.resolve(), args.base_commit, args.recipes.resolve())
        else:
            if args.output is None:
                parser.error("build requires --output")
            build(
                args.repo.resolve(),
                args.base_commit,
                args.recipes.resolve(),
                args.output.resolve(),
            )
    except (
        OSError,
        ValueError,
        subprocess.CalledProcessError,
        json.JSONDecodeError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
