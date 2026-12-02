import click
import pytest
from click.shell_completion import CompletionItem
from click.testing import CliRunner


def test_alias_invokes_canonical_command_context():
    cli = click.Group()

    @cli.command(name="checkout")
    @click.option("--path", required=True)
    @click.pass_context
    def checkout(ctx, path):
        click.echo(f"{ctx.info_name}:{ctx.parent.invoked_subcommand}:{path}")

    cli.add_command_alias("co", "checkout")

    result = CliRunner().invoke(cli, ["co", "--path", "worktree"])

    assert result.exit_code == 0
    assert result.output == "checkout:checkout:worktree\n"


def test_alias_is_not_listed_in_help_or_info_dict():
    cli = click.Group()
    cli.add_command(click.Command("publish", help="Send the release."))
    cli.add_command_alias("ship", "publish")

    result = CliRunner().invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "publish" in result.output
    assert "ship" not in result.output
    assert cli.list_commands(click.Context(cli)) == ["publish"]

    info = cli.to_info_dict(click.Context(cli))
    assert list(info["commands"]) == ["publish"]


def test_alias_is_suggested_in_completion_with_canonical_help():
    cli = click.Group()
    cli.add_command(click.Command("checkout", help="Check out a branch."))
    cli.add_command_alias("co", "checkout")

    completions = cli.shell_complete(click.Context(cli), "c")

    assert all(isinstance(item, CompletionItem) for item in completions)
    assert [(item.value, item.help) for item in completions] == [
        ("checkout", "Check out a branch."),
        ("co", "Check out a branch."),
    ]


def test_alias_for_hidden_command_is_not_suggested():
    cli = click.Group()
    cli.add_command(click.Command("internal", hidden=True))
    cli.add_command_alias("int", "internal")

    assert cli.shell_complete(click.Context(cli), "int") == []


def test_alias_registration_rejects_collisions_and_noncanonical_targets():
    cli = click.Group()
    cli.add_command(click.Command("publish"))
    cli.add_command_alias("ship", "publish")

    with pytest.raises(ValueError):
        cli.add_command_alias("publish", "publish")
    with pytest.raises(ValueError):
        cli.add_command_alias("ship", "publish")
    with pytest.raises(ValueError):
        cli.add_command_alias("send", "ship")
    with pytest.raises(ValueError):
        cli.add_command_alias("missing-alias", "missing")

    assert set(cli.commands) == {"publish"}
    assert cli.get_command(click.Context(cli), "ship") is cli.commands["publish"]


def test_canonical_command_cannot_be_registered_under_an_alias_name():
    cli = click.Group()
    command = click.Command("publish")
    cli.add_command(command)
    cli.add_command_alias("ship", "publish")

    with pytest.raises(ValueError):
        cli.add_command(click.Command("other"), "ship")

    assert cli.commands == {"publish": command}
    assert cli.get_command(click.Context(cli), "ship") is command
