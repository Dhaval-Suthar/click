# Add allowed filename suffixes to `click.Path`

Extend `click.Path` with an optional `allowed_suffixes` argument. When omitted (`None`), path conversion must behave as it does today. When supplied, validate file-like path values against the allow-list while preserving the existing path conversion, `exists`, `file_okay`, `dir_okay`, permission, `resolve_path`, `path_type`, and `allow_dash` behavior.

The suffix policy must be explicit and consistent:

- Normalize suffix values with Unicode case-folding. Accept either `".txt"` or `"txt"` as a suffix spelling (the latter means `.txt`). A single string may be supplied as shorthand for a one-item allow-list. An empty iterable is an active allow-list that rejects every file-like path; empty suffix entries and `"."` are invalid and raise `ValueError`.
- Match suffixes against the basename only. A configured compound suffix such as `.tar.gz` matches `archive.tar.gz`; a configured `.gz` also matches that filename because matching may begin at any suffix boundary after the first character of the basename. Matching is case-insensitive.
- A filename with no suffix is rejected when an allow-list is active. Dotfiles such as `.env`, and names ending in a dot, have no suffix for this purpose. A rejected value must raise `click.BadParameter` with an actionable message that mentions an allowed suffix.
- Existing directories are not subject to filename suffix validation. The `-` stream sentinel remains exempt when `allow_dash=True`.
- With `exists=False`, a nonexistent filename is still checked against the suffix allow-list before being returned. Existing path conversion and `path_type` conversion must remain unchanged.

Document the new option in the `click.Path` API docstring. Add focused feature tests under `tests/test_feature.py`. The patch in `solution/solution.patch` must apply to the exact base commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. Keep all changes within this recipe directory; do not add packaging-level `task.toml` or `test.sh` files.
