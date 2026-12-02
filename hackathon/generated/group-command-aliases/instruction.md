# Group command aliases

Add explicit aliases for commands registered on a Click `Group`.

Implement `Group.add_command_alias(alias: str, command_name: str) -> None`. It registers `alias` as another invocation spelling for the already-registered canonical `command_name`:

- Invoking an alias must execute the canonical command with its normal arguments and options. The subcommand context's `info_name` and the group's `invoked_subcommand` should use the canonical registered name, not the alias.
- Aliases must not be returned by `list_commands` and must not create duplicate entries in group help or the group info dictionary.
- Command-name shell completion must suggest registered aliases alongside canonical commands, with the aliased command's short help. An alias for a hidden command must not be suggested.
- An alias cannot reuse an exact existing canonical command name or alias name. Its target must be an existing canonical command (not another alias). These invalid registrations must raise `ValueError` and must not change the group's registrations.
- `Group.add_command` must raise `ValueError` if a new registered command name collides with an existing alias. Preserve the existing behavior for registering/replacing canonical command names that do not collide with aliases.

Keep all changes within Click's existing `Group` API and maintain its existing behavior when no aliases are registered. Add no dependencies.
