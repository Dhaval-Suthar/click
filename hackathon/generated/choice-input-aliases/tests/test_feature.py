import click
import pytest
from click.testing import CliRunner


def test_alias_returns_canonical_choice():
    choice = click.Choice(["standard", "express"], aliases={"std": "standard"})

    assert choice.convert("std", None, None) == "standard"


def test_command_callback_receives_canonical_choice():
    @click.command()
    @click.argument(
        "mode", type=click.Choice(["standard"], aliases={"std": "standard"})
    )
    def command(mode):
        click.echo(mode)

    result = CliRunner().invoke(command, ["std"])

    assert result.exit_code == 0
    assert result.output == "standard\n"


def test_alias_respects_case_sensitivity():
    sensitive = click.Choice(["standard"], aliases={"std": "standard"})

    with pytest.raises(click.BadParameter):
        sensitive.convert("STD", None, None)

    insensitive = click.Choice(
        ["standard"], case_sensitive=False, aliases={"std": "standard"}
    )
    assert insensitive.convert("STD", None, None) == "standard"


def test_alias_uses_context_token_normalizer():
    context = click.Context(
        click.Command("cmd"),
        token_normalize_func=lambda value: value.replace("-", "_"),
    )
    choice = click.Choice(["standard"], aliases={"legacy_mode": "standard"})

    assert choice.convert("legacy-mode", None, context) == "standard"


def test_alias_target_must_be_a_declared_choice():
    with pytest.raises(ValueError, match="Alias 'std' targets invalid choice 'fast'"):
        click.Choice(["standard"], aliases={"std": "fast"})


def test_alias_cannot_collide_with_choice_after_casefolding():
    choice = click.Choice(
        ["standard"], case_sensitive=False, aliases={"STANDARD": "standard"}
    )

    with pytest.raises(click.BadParameter, match="collides with choice"):
        choice.convert("standard", None, None)


def test_alias_collisions_are_rejected_independent_of_mapping_order():
    messages = []

    for aliases in (
        {"STD": "standard", "std": "standard"},
        {"std": "standard", "STD": "standard"},
    ):
        choice = click.Choice(["standard"], case_sensitive=False, aliases=aliases)

        with pytest.raises(click.BadParameter, match="collides with alias") as error:
            choice.convert("std", None, None)

        messages.append(str(error.value))

    assert messages[0] == messages[1]


def test_alias_collision_uses_context_normalizer():
    context = click.Context(
        click.Command("cmd"),
        token_normalize_func=lambda value: value.replace("-", "_"),
    )
    choice = click.Choice(["legacy_mode"], aliases={"legacy-mode": "legacy_mode"})

    with pytest.raises(click.BadParameter, match="collides with choice"):
        choice.convert("legacy_mode", None, context)
