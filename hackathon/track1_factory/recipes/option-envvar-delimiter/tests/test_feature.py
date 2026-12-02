import click
from click.testing import CliRunner


class PipeSplitType(click.ParamType):
    name = "pipe-split"
    envvar_list_splitter = "|"


def test_option_envvar_delimiter_preserves_empty_fields():
    @click.command()
    @click.option("--item", multiple=True, envvar="ITEMS", envvar_delimiter=",")
    def command(item):
        click.echo(repr(item))

    result = CliRunner().invoke(command, env={"ITEMS": ",alpha,,beta,"})

    assert result.exception is None
    assert result.output == "('', 'alpha', '', 'beta', '')\n"


def test_option_envvar_delimiter_overrides_param_type_splitter():
    @click.command()
    @click.option(
        "--item",
        multiple=True,
        envvar="ITEMS",
        envvar_delimiter=",",
        type=PipeSplitType(),
    )
    def command(item):
        click.echo(repr(item))

    result = CliRunner().invoke(command, env={"ITEMS": "north,south"})

    assert result.exception is None
    assert result.output == "('north', 'south')\n"

    @click.command()
    @click.option("--item", multiple=True, envvar="ITEMS", type=PipeSplitType())
    def fallback_command(item):
        click.echo(repr(item))

    fallback_result = CliRunner().invoke(
        fallback_command, env={"ITEMS": "north|south"}
    )

    assert fallback_result.exception is None
    assert fallback_result.output == "('north', 'south')\n"


def test_option_envvar_delimiter_preserves_default_when_envvar_unset():
    @click.command()
    @click.option(
        "--item",
        multiple=True,
        envvar="OPTION_ENVVAR_DELIMITER_DEFAULT_TEST",
        envvar_delimiter=",",
        default=("fallback",),
    )
    def command(item):
        click.echo(repr(item))

    result = CliRunner().invoke(
        command, env={"OPTION_ENVVAR_DELIMITER_DEFAULT_TEST": None}
    )

    assert result.exception is None
    assert result.output == "('fallback',)\n"


def test_option_envvar_delimiter_splits_multiple_nargs_values():
    @click.command()
    @click.option(
        "--pair",
        nargs=2,
        multiple=True,
        envvar="PAIRS",
        envvar_delimiter=",",
    )
    def command(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(command, env={"PAIRS": "left,1,right,2"})

    assert result.exception is None
    assert result.output == "(('left', '1'), ('right', '2'))\n"


def test_option_envvar_delimiter_does_not_split_cli_tokens():
    @click.command()
    @click.option("--item", multiple=True, envvar_delimiter=",")
    def command(item):
        click.echo(repr(item))

    result = CliRunner().invoke(command, ["--item", "left,right"])

    assert result.exception is None
    assert result.output == "('left,right',)\n"


def test_option_envvar_delimiter_must_not_be_empty():
    try:
        click.Option(["--item"], envvar_delimiter="")
    except ValueError as error:
        assert "must not be empty" in str(error)
    else:
        raise AssertionError("an empty envvar_delimiter must be rejected")
