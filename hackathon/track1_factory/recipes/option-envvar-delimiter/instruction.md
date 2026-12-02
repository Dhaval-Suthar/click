# Add per-option environment-variable delimiters

Implement an optional `envvar_delimiter` keyword on `click.Option` (including the `@click.option` decorator path) for splitting multi-value option values read from an environment variable.

When an option has `multiple=True` or `nargs != 1`, use the configured delimiter as a literal separator. Splitting must preserve empty fields, including those created by repeated or leading/trailing separators. The delimiter must be non-empty when provided. If it is omitted, continue using `self.type.split_envvar_value`, so existing `ParamType.envvar_list_splitter` customizations remain effective. An explicit option delimiter takes precedence over the parameter type's splitter.

This setting affects only environment-variable values. It must not change CLI token parsing. When the environment variable is unset (or is otherwise treated as unset by Click), normal defaults must still apply. Cover both `multiple=True` and a multi-value `nargs` option, as well as delimiter precedence, empty fields, defaults, and unchanged CLI behavior.
