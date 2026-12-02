# Click Coding Task Factory prototype

This is the first Track 1 vertical slice for the Innodata AI Hackathon. It uses the current `pallets/click` checkout as the source repository and targets Harbor task packages. Click is the appropriate starter repository for Track 1; this does not implement the Visual Task Factory track.

## Current state

The offline proposal prototype and deterministic Harbor packager are implemented. `propose.py` defaults to a fixture provider and supports an opt-in OpenAI-compatible chat-completions endpoint. Five separate task recipes and generated Harbor package directories now exist. **They are not yet fully validated for submission:** source patches apply to the pinned base, but the pytest suites and Harbor nop/oracle reward matrix still need to run in an environment with pytest, Docker, and Harbor.

The current five-task portfolio is:

1. Group command aliases with clear dispatch, help, and completion behavior.
2. Choice aliases that still return canonical choice values and respect normalization.
3. Per-option environment-variable list delimiters.
4. Path parameter suffix allow-lists with well-defined handling of paths without suffixes.
5. Parameter-source detail that reveals which environment variable supplied a value, without changing the existing coarse source enum.

The task recipes have distinct behavior contracts and variation signatures, but novelty and judging quality still require human review against `8.5.1`. The mock proposal output is marked `unverified-review-required`; it is a planning artifact, not evidence that features are novel.

## Pinned repository

Use Click release `8.5.1`:

```text
cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
```

The full hash is inserted into every generated `task.toml` and Dockerfile. The generated environment checks out that exact commit, installs the project and pytest, and disables network access at task runtime. The Docker build itself needs network access to fetch Click and Python dependencies.

## Offline proposal demo

The default provider is a local fixture, so the prototype can be demonstrated without credentials or network access:

```sh
python3 hackathon/track1_factory/propose.py \
  --repo . \
  --base-commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
  --provider mock \
  --output hackathon/track1_factory/runs/mock_proposals.json
```

This reads tracked symbols and existing pytest node IDs from the pinned Git tree, validates five distinct proposal records, and writes the sample output. The mock proposals are ideas only; novelty remains marked unverified.

For a future OpenAI-compatible endpoint, set `OPENAI_MODEL` and `OPENAI_API_KEY` in the environment, optionally set `OPENAI_BASE_URL`, then explicitly use `--provider openai-compatible`. The default base URL is `https://api.openai.com/v1`; localhost endpoints can be used without a key. No API request is made in mock mode. The request contains the repository's symbol/test-name inventory, not full source files. The provider name and model are recorded in the output; the API key is not.

## Recipe contract

`--recipes` must contain exactly five subdirectories. Each directory contains:

```text
<recipe>/
├── recipe.toml
├── instruction.md
├── solution/
│   └── solution.patch
└── tests/
    ├── fail_to_pass.json
    ├── pass_to_pass.json
    └── test_*.py
```

`recipe.toml` requires `id`, `title`, `summary`, and a task-specific `variation_signature`. It may also set `category` and string `tags`. `fail_to_pass.json` contains feature pytest node IDs relative to the package's `tests/` directory, such as `test_feature.py::test_new_behavior`. `pass_to_pass.json` contains existing Click test IDs relative to the repository's `tests/` directory, such as `test_options.py::test_multiple_envvar` (or `tests/test_options.py::...`). The generated test runner executes the feature suite from the package and the regression suite from the pinned checkout separately, gates reward on every regression test passing, then scores the fraction of feature tests passing.

Each task's `solution.patch` must apply cleanly to the recorded base commit; `validate` checks this by extracting that commit and running `git apply --check`. `fail_to_pass.json` must contain only feature tests that fail on the untouched base. `pass_to_pass.json` must contain existing regression tests that pass on both the untouched base and the oracle patch. The oracle/nop Docker validation is still a required next step.

## Usage

From the repository root, to revalidate and rebuild the five packages:

```sh
python3 hackathon/track1_factory/factory.py validate \
  --repo . \
  --base-commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
  --recipes hackathon/track1_factory/recipes

python3 hackathon/track1_factory/factory.py build \
  --repo . \
  --base-commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
  --recipes hackathon/track1_factory/recipes \
  --output hackathon/generated
```

Then validate each generated task using Harbor 0.25.x and Docker:

```sh
harbor run -p hackathon/generated/<task-id> -a nop -k 1 -o out/nop --no-delete -y
harbor run -p hackathon/generated/<task-id> -a oracle -k 1 -o out/oracle --no-delete -y
```

Expected: nop reward `0.0` (new feature tests fail, regression tests pass); oracle reward `1.0`. `runs/local-validation.log` records local recipe, patch, package, and prototype-unit-test checks. The nop/oracle logs are still missing: this environment has neither Docker nor Harbor, and pytest is not installed, so run the matrix in a configured environment before submission.

## Prototype constraints / follow-up

- The proposal stage is API-ready but defaults to a deterministic mock. It does not call a remote model unless explicitly configured. The current recipes are a prototype corpus, not model-produced task code; a production automation pass should generate and validate tests and oracle patches. Declare the selected provider/model in the final technical explanation.
- The Docker build fetches the repository and packages from the network. The verifier runs with Harbor `network_mode = "no-network"`; image construction fetches the pinned source and Python dependencies.
- Before claiming novelty, check each feature at the pinned commit and test realistic interactions, negative cases, and existing behavior.
- Add mutation checks for each feature test suite, plus a recorded end-to-end walkthrough, before submission.
