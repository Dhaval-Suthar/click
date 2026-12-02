#!/usr/bin/env python3
"""Generate five candidate Click feature-task proposals, offline or via API.

The mock provider makes the pipeline demonstrable without credentials. The
OpenAI-compatible provider is opt-in and uses only standard-library HTTP.
Proposal generation is an ideation stage; results still need executable tests,
solution patches, and Harbor nop/oracle validation before submission.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from typing import Protocol

ROOT = Path(__file__).resolve().parent
MOCK_FIXTURE = ROOT / "fixtures/mock_proposals.json"
PROPOSAL_COUNT = 5
CONTEXT_FILES = (
    "src/click/core.py",
    "src/click/types.py",
    "src/click/testing.py",
)
REQUIRED_FIELDS = {
    "id",
    "title",
    "summary",
    "source_files",
    "behavior_contract",
    "variation_signature",
    "test_strategy",
}


@dataclass(frozen=True)
class Proposal:
    id: str
    title: str
    summary: str
    source_files: list[str]
    behavior_contract: str
    variation_signature: str
    test_strategy: list[str]


class Provider(Protocol):
    name: str
    model: str

    def generate(self, prompt: str) -> list[dict[str, Any]]: ...


class TestCollector(ast.NodeVisitor):
    def __init__(self, test_path: str) -> None:
        self.test_path = test_path
        self.parents: list[str] = []
        self.node_ids: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.parents.append(node.name)
        self.generic_visit(node)
        self.parents.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_test(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_test(node)

    def _visit_test(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if node.name.startswith("test_"):
            self.node_ids.append(
                "::".join([self.test_path, *self.parents, node.name])
            )
        self.generic_visit(node)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def repository_context(repo: Path, commit: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", commit):
        raise ValueError("base commit must be a full 40-character Git hash")
    resolved = git(repo, "rev-parse", f"{commit}^{{commit}}")
    if resolved.lower() != commit.lower():
        raise ValueError(f"base commit resolved unexpectedly: {resolved}")
    tracked = set(git(repo, "ls-tree", "-r", "--name-only", resolved).splitlines())
    modules: dict[str, list[str]] = {}
    test_ids: list[str] = []

    for relative_path in CONTEXT_FILES:
        if relative_path not in tracked:
            raise ValueError(f"{relative_path} does not exist at {resolved}")
        source = git(repo, "show", f"{resolved}:{relative_path}")
        tree = ast.parse(source, filename=relative_path)
        modules[relative_path] = [
            node.name
            for node in tree.body
            if isinstance(
                node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            )
        ]

    test_paths = [
        path
        for path in tracked
        if path.startswith("tests/") and path.endswith(".py")
    ]
    for test_path in sorted(test_paths):
        if not any(
            test_path.startswith(prefix)
            for prefix in ("tests/test_", "tests/test_types/", "tests/test_utils/")
        ):
            continue
        source = git(repo, "show", f"{resolved}:{test_path}")
        try:
            tree = ast.parse(source, filename=test_path)
        except SyntaxError:
            continue
        collector = TestCollector(test_path)
        collector.visit(tree)
        test_ids.extend(collector.node_ids)

    return {
        "repository": "pallets/click",
        "base_commit": resolved,
        "python_version": "3.11+",
        "test_runner": "pytest",
        "modules": modules,
        "existing_test_examples": test_ids[:80],
        "constraints": [
            "Propose feature development only; bug fixes are out of scope.",
            "Generated behavior must not already exist at the base commit.",
            "A task must be testable offline with Click's own pytest suite.",
            "The five tasks must differ in behavior, rules, or interactions.",
            "Return proposals only; do not claim novelty without source review.",
        ],
    }


def build_prompt(context: dict[str, Any]) -> str:
    schema = {
        "tasks": [
            {
                "id": "lowercase-kebab-case-id",
                "title": "Short user-facing title",
                "summary": "Feature request in one or two sentences",
                "source_files": ["existing repository paths"],
                "behavior_contract": "Precise observable behavior and edge cases",
                "variation_signature": "What makes this task behaviorally distinct",
                "test_strategy": ["Concrete unit or integration test case"],
            }
        ]
    }
    return (
        "You are planning five independent coding tasks for the Innodata AI "
        "Hackathon Track 1. Produce exactly five feature-development task "
        "proposals for the supplied pallets/click repository context. Do not "
        "propose bug fixes, security vulnerabilities, network-dependent tests, "
        "or features already indicated by the available symbols/tests. Do not "
        "write code or patches. Return only a JSON object matching this shape "
        f"(the tasks array must contain exactly {PROPOSAL_COUNT} items):\n"
        f"{json.dumps(schema, indent=2)}\n\n"
        "Repository context:\n"
        f"{json.dumps(context, indent=2)}"
    )


def parse_proposals(raw: str) -> list[dict[str, Any]]:
    text = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    document = json.loads(text)
    if not isinstance(document, dict) or not isinstance(document.get("tasks"), list):
        raise ValueError("model response must be a JSON object with a tasks array")
    tasks = document["tasks"]
    if not all(isinstance(task, dict) for task in tasks):
        raise ValueError("each task proposal must be a JSON object")
    return tasks


def validate_proposals(
    items: list[dict[str, Any]], context: dict[str, Any]
) -> list[Proposal]:
    if len(items) != PROPOSAL_COUNT:
        raise ValueError(f"expected exactly five task proposals, received {len(items)}")

    known_files = set(context["modules"])
    ids: set[str] = set()
    signatures: set[str] = set()
    proposals = []

    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"proposal {index} must be a JSON object")
        missing = REQUIRED_FIELDS - item.keys()
        if missing:
            raise ValueError(f"proposal {index} is missing fields: {sorted(missing)}")
        if not isinstance(item["id"], str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*", item["id"]
        ):
            raise ValueError(f"proposal {index} has an invalid id")
        if item["id"] in ids:
            raise ValueError(f"duplicate proposal id: {item['id']}")
        for key in ("title", "summary", "behavior_contract", "variation_signature"):
            if not isinstance(item[key], str) or not item[key].strip():
                raise ValueError(
                    f"proposal {item['id']}: {key} must be a non-empty string"
                )
        signature = item["variation_signature"].strip()
        if len(signature) < 20 or signature in signatures:
            raise ValueError(
                f"proposal {item['id']}: variation is missing or duplicated"
            )
        if not isinstance(item["source_files"], list) or not item["source_files"]:
            raise ValueError(
                f"proposal {item['id']}: source_files must be a non-empty list"
            )
        if not all(
            isinstance(path, str) and path in known_files
            for path in item["source_files"]
        ):
            raise ValueError(
                f"proposal {item['id']}: source_files must reference inspected modules"
            )
        if not isinstance(item["test_strategy"], list) or not item["test_strategy"]:
            raise ValueError(
                f"proposal {item['id']}: test_strategy must be a non-empty list"
            )
        if not all(
            isinstance(case, str) and case.strip()
            for case in item["test_strategy"]
        ):
            raise ValueError(
                f"proposal {item['id']}: test cases must be non-empty strings"
            )

        proposal = Proposal(
            id=item["id"],
            title=item["title"],
            summary=item["summary"],
            source_files=item["source_files"],
            behavior_contract=item["behavior_contract"],
            variation_signature=signature,
            test_strategy=item["test_strategy"],
        )
        ids.add(proposal.id)
        signatures.add(signature)
        proposals.append(proposal)

    return proposals


class MockProvider:
    name = "mock"
    model = "fixture-v1"

    def __init__(self, fixture: Path = MOCK_FIXTURE) -> None:
        self.fixture = fixture

    def generate(self, prompt: str) -> list[dict[str, Any]]:
        del prompt
        return parse_proposals(self.fixture.read_text())


class OpenAICompatibleProvider:
    name = "openai-compatible"

    def __init__(
        self,
        model: str,
        api_key: str | None,
        base_url: str,
        timeout: float = 60.0,
    ) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def generate(self, prompt: str) -> list[dict[str, Any]]:
        body = json.dumps(
            {
                "model": self.model,
                "temperature": 0.2,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Return valid JSON only. Follow the requested schema "
                            "exactly."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            }
        ).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"model API returned HTTP {error.code}") from None
        except urllib.error.URLError as error:
            raise RuntimeError(f"model API request failed: {error.reason}") from None

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError(
                "model API response did not contain a chat completion"
            ) from error
        if not isinstance(content, str):
            raise ValueError("model API returned non-text message content")
        return parse_proposals(content)


def make_provider(name: str) -> Provider:
    if name == "mock":
        return MockProvider()
    if name == "openai-compatible":
        model = os.environ.get("OPENAI_MODEL")
        if not model:
            raise ValueError("set OPENAI_MODEL to use the OpenAI-compatible provider")
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        api_key = os.environ.get("OPENAI_API_KEY")
        parsed_url = urllib.parse.urlsplit(base_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.hostname:
            raise ValueError("OPENAI_BASE_URL must be an HTTP or HTTPS URL")
        if parsed_url.username or parsed_url.password:
            raise ValueError("do not put credentials in OPENAI_BASE_URL")
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if not api_key and parsed_url.hostname not in local_hosts:
            raise ValueError(
                "set OPENAI_API_KEY for remote OpenAI-compatible endpoints"
            )
        return OpenAICompatibleProvider(
            model=model,
            api_key=api_key,
            base_url=base_url,
        )
    raise ValueError(f"unsupported provider: {name}")


def generate(repo: Path, commit: str, provider: Provider) -> dict[str, Any]:
    context = repository_context(repo, commit)
    prompt = build_prompt(context)
    proposals = validate_proposals(provider.generate(prompt), context)
    return {
        "provider": provider.name,
        "model": provider.model,
        "base_commit": context["base_commit"],
        "generated_at": datetime.now(UTC).isoformat(),
        "proposal_count": len(proposals),
        "novelty_status": "unverified-review-required",
        "tasks": [asdict(proposal) for proposal in proposals],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo", type=Path, required=True, help="local Click Git clone"
    )
    parser.add_argument("--base-commit", required=True, help="full commit hash")
    parser.add_argument(
        "--provider",
        choices=("mock", "openai-compatible"),
        default="mock",
        help="mock is offline; API mode reads OPENAI_* environment variables",
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="proposal JSON output"
    )
    args = parser.parse_args(argv)

    try:
        result = generate(
            args.repo.resolve(), args.base_commit, make_provider(args.provider)
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        f"Wrote {result['proposal_count']} proposals using "
        f"{result['provider']}:{result['model']} at {result['base_commit']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
