from __future__ import annotations

import json
import pathlib
import tempfile
import unittest

import hackathon.track1_factory.factory as factory


BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


class FactoryTests(unittest.TestCase):
    def test_generated_metadata_pins_full_commit_and_disables_runtime_network(
        self,
    ) -> None:
        metadata = factory.task_toml(
            {
                "id": "choice-aliases",
                "title": "Choice aliases",
                "summary": "Accept aliases for configured choices.",
                "variation_signature": "Alias conversion preserves canonical values.",
                "category": "programming",
                "tags": ["click", "parameters"],
            },
            BASE_COMMIT,
        )
        self.assertIn(f'base_commit = "{BASE_COMMIT}"', metadata)
        self.assertIn('repository = "https://github.com/pallets/click"', metadata)
        self.assertIn('license = "BSD-3-Clause"', metadata)
        self.assertIn('summary = "Accept aliases for configured choices."', metadata)
        self.assertIn('network_mode = "no-network"', metadata)

    def test_dockerfile_checks_out_pinned_commit_and_installs_pytest(
        self,
    ) -> None:
        contents = factory.dockerfile(BASE_COMMIT)
        self.assertIn(f"checkout --detach {BASE_COMMIT}", contents)
        self.assertIn("pip install --no-cache-dir pytest", contents)
        self.assertIn("COPY tests /task/tests", contents)

    def test_runner_scores_features_and_gates_on_regressions(self) -> None:
        runner = factory.test_runner()
        compile(runner, "generated-test-runner", "exec")
        self.assertIn('"fail_to_pass.json", "feature-results.xml"', runner)
        self.assertIn('"pass_to_pass.json", "regression-results.xml"', runner)
        self.assertIn('str(root / node_id) for node_id in node_ids', runner)
        self.assertIn('f"/workspace/click/{test_file}"', runner)
        self.assertIn("regression_passed != regression_total", runner)
        self.assertIn("feature_passed / feature_total", runner)

    def test_solution_patch_must_apply_to_the_pinned_commit(self) -> None:
        repo = pathlib.Path(__file__).resolve().parents[3]
        patch_text = (
            "diff --git a/task-factory-test.txt b/task-factory-test.txt\n"
            "new file mode 100644\n"
            "--- /dev/null\n"
            "+++ b/task-factory-test.txt\n"
            "@@ -0,0 +1 @@\n"
            "+sample\n"
        )
        with tempfile.TemporaryDirectory() as temporary:
            patch = pathlib.Path(temporary) / "solution.patch"
            patch.write_text(patch_text)
            factory.validate_solution_patch(repo, BASE_COMMIT, patch)

    def test_recipe_validation_requires_exactly_five_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            recipes = pathlib.Path(temporary)
            (recipes / "only-one").mkdir()
            with self.assertRaisesRegex(ValueError, "expected exactly 5"):
                factory.load_recipes(recipes)

    def test_recipe_validation_requires_independent_test_lists(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            recipes = pathlib.Path(temporary)
            for index in range(5):
                recipe = recipes / f"task-{index}"
                (recipe / "solution").mkdir(parents=True)
                (recipe / "tests").mkdir()
                (recipe / "recipe.toml").write_text(
                    f'id = "task-{index}"\n'
                    f'title = "Feature {index}"\n'
                    f'summary = "A useful task summary for feature {index}."\n'
                    f'variation_signature = "Unique behavior contract number '
                    f'{index:02d}."\n'
                )
                (recipe / "instruction.md").write_text("Build the feature.\n")
                (recipe / "solution/solution.patch").write_text(
                    "diff --git a/x b/x\n"
                )
                (recipe / "tests/test_feature.py").write_text(
                    "def test_new_behavior():\n    pass\n"
                )
                (recipe / "tests/fail_to_pass.json").write_text(
                    json.dumps(["test_feature.py::test_new_behavior"])
                )
                (recipe / "tests/pass_to_pass.json").write_text(
                    json.dumps(["test_feature.py::test_new_behavior"])
                )
            with self.assertRaisesRegex(ValueError, "must not overlap"):
                factory.load_recipes(recipes)


if __name__ == "__main__":
    unittest.main()
