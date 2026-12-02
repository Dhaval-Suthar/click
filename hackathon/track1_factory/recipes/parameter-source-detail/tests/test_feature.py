import click
import pytest
from click.testing import CliRunner


def _invoke_source_name(*, option_kwargs=None, args=None, env=None, **invoke_kwargs):
    option_kwargs = {"default": "local", **(option_kwargs or {})}

    @click.command()
    @click.pass_context
    @click.option("--value", **option_kwargs)
    def cli(ctx, value):
        return ctx.get_parameter_source("value"), ctx.get_parameter_source_name("value")

    return CliRunner().invoke(
        cli, args or [], env=env or {}, standalone_mode=False, **invoke_kwargs
    )


def test_explicit_envvar_reports_exact_name_and_preserves_coarse_source():
    result = _invoke_source_name(option_kwargs={"envvar": "SERVICE_PORT"}, env={"SERVICE_PORT": "8080"})

    assert result.exception is None
    assert result.return_value == (click.ParameterSource.ENVIRONMENT, "SERVICE_PORT")


def test_multiple_envvar_candidates_report_first_non_empty_candidate():
    result = _invoke_source_name(
        option_kwargs={"envvar": ["PRIMARY_VALUE", "FALLBACK_VALUE"]},
        env={"PRIMARY_VALUE": "", "FALLBACK_VALUE": "from-fallback"},
    )

    assert result.exception is None
    assert result.return_value == (click.ParameterSource.ENVIRONMENT, "FALLBACK_VALUE")


def test_first_of_multiple_non_empty_candidates_wins():
    result = _invoke_source_name(
        option_kwargs={"envvar": ["FIRST_VALUE", "SECOND_VALUE"]},
        env={"FIRST_VALUE": "first", "SECOND_VALUE": "second"},
    )

    assert result.exception is None
    assert result.return_value == (click.ParameterSource.ENVIRONMENT, "FIRST_VALUE")


def test_explicit_envvar_precedes_auto_envvar_candidate():
    result = _invoke_source_name(
        option_kwargs={"envvar": "EXPLICIT_VALUE"},
        env={"EXPLICIT_VALUE": "explicit", "AUTO_VALUE": "automatic"},
        auto_envvar_prefix="AUTO",
    )

    assert result.exception is None
    assert result.return_value == (click.ParameterSource.ENVIRONMENT, "EXPLICIT_VALUE")


def test_auto_envvar_reports_generated_name():
    result = _invoke_source_name(
        env={"AUTO_VALUE": "automatic"}, auto_envvar_prefix="auto"
    )

    assert result.exception is None
    assert result.return_value == (click.ParameterSource.ENVIRONMENT, "AUTO_VALUE")


@pytest.mark.parametrize(
    ("args", "invoke_kwargs", "expected_source", "input_value"),
    [
        pytest.param(["--value", "cli"], {}, click.ParameterSource.COMMANDLINE, "", id="commandline"),
        pytest.param([], {"default_map": {"value": "mapped"}}, click.ParameterSource.DEFAULT_MAP, "", id="default-map"),
        pytest.param([], {}, click.ParameterSource.DEFAULT, "", id="default"),
        pytest.param([], {}, click.ParameterSource.PROMPT, "prompted\n", id="prompt"),
    ],
)
def test_non_environment_sources_have_no_source_name(
    args, invoke_kwargs, expected_source, input_value
):
    option_kwargs = (
        {"prompt": True, "default": click.core.UNSET}
        if expected_source == click.ParameterSource.PROMPT
        else {}
    )
    result = _invoke_source_name(
        option_kwargs=option_kwargs,
        args=args,
        env={},
        input=input_value,
        **invoke_kwargs,
    )

    assert result.exception is None
    assert result.return_value == (expected_source, None)
