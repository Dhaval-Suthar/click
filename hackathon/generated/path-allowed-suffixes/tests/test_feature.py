import pathlib

import pytest

import click


def test_allowed_suffix_is_case_insensitive_and_preserves_path_type(tmp_path):
    path = tmp_path / "report.TxT"
    path.touch()

    result = click.Path(
        exists=True, allowed_suffixes=["TXT"], path_type=pathlib.Path
    ).convert(str(path), None, None)

    assert result == path
    assert isinstance(result, pathlib.Path)


@pytest.mark.parametrize("name", ["README", ".env", "trailing."])
def test_suffix_free_names_are_rejected(tmp_path, name):
    with pytest.raises(click.BadParameter, match="allowed suffix"):
        click.Path(allowed_suffixes=["txt"]).convert(str(tmp_path / name), None, None)

    trailing_dot_with_configured_suffix = tmp_path / "trailing.bar."
    with pytest.raises(click.BadParameter, match="allowed suffix"):
        click.Path(allowed_suffixes=["bar."]).convert(
            str(trailing_dot_with_configured_suffix), None, None
        )

    with pytest.raises(click.BadParameter, match="allowed suffix"):
        click.Path(allowed_suffixes=[]).convert(str(tmp_path / "file.txt"), None, None)
    with pytest.raises(ValueError, match="allowed suffixes cannot be empty"):
        click.Path(allowed_suffixes=[""])
    with pytest.raises(ValueError, match="allowed suffixes cannot be empty"):
        click.Path(allowed_suffixes=["."])


def test_compound_suffixes_match_at_any_suffix_boundary(tmp_path):
    path = tmp_path / "archive.TAR.GZ"
    path.touch()

    assert click.Path(allowed_suffixes=[".gz"]).convert(str(path), None, None) == str(
        path
    )
    assert click.Path(allowed_suffixes=[".TAR.GZ"]).convert(
        str(path), None, None
    ) == str(path)

    with pytest.raises(click.BadParameter, match="allowed suffix"):
        click.Path(allowed_suffixes=["zip"]).convert(str(path), None, None)


def test_missing_paths_are_checked_but_existence_errors_are_preserved(tmp_path):
    missing_txt = tmp_path / "missing.txt"
    missing_without_suffix = tmp_path / "missing"

    assert click.Path(allowed_suffixes="TXT").convert(
        str(missing_txt), None, None
    ) == str(missing_txt)
    with pytest.raises(click.BadParameter, match="allowed suffix"):
        click.Path(allowed_suffixes=["txt"]).convert(
            str(missing_without_suffix), None, None
        )
    with pytest.raises(click.BadParameter, match="does not exist"):
        click.Path(exists=True, allowed_suffixes=["txt"]).convert(
            str(missing_txt), None, None
        )


def test_directories_and_dash_keep_existing_path_behavior(tmp_path):
    directory = tmp_path / "folder"
    directory.mkdir()

    assert click.Path(exists=True, allowed_suffixes=["txt"]).convert(
        str(directory), None, None
    ) == str(directory)
    with pytest.raises(click.BadParameter, match="is a directory"):
        click.Path(
            exists=True, dir_okay=False, allowed_suffixes=["txt"]
        ).convert(str(directory), None, None)

    assert click.Path(allow_dash=True, allowed_suffixes=["txt"]).convert(
        "-", None, None
    ) == "-"
