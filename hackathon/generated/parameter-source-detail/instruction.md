# Report the environment-variable name used for a parameter

Add a read-only `Context.get_parameter_source_name(name)` API to Click. It must return the exact environment-variable name that supplied the parameter's value, or `None` when the value did not come from an environment variable. Keep `Context.get_parameter_source(name)` and the existing `ParameterSource` enum unchanged; the new API supplements rather than replaces that coarse source classification.

The reported name must be the variable whose value Click actually selected:

- For an explicit `envvar="NAME"`, return `"NAME"` when that variable supplies the value.
- For `envvar=["FIRST", "SECOND"]`, use Click's existing candidate order and report the first non-empty variable selected. An absent or empty candidate must not be reported if Click continues to a later candidate.
- When an option has no selected explicit envvar and uses `auto_envvar_prefix`, report the generated name (for example, `AUTO_PORT` for `--port` under prefix `AUTO`). Explicit candidates retain precedence over the automatic candidate.
- Return `None` for command-line input, local defaults, default-map values, and prompted values.

Store enough per-context state for the getter to describe the resolved parameter source, including when parameters sharing a name are arbitrated. Do not add a public setter or alter current source precedence/value behavior. Document the new method in the `Context` API docstring.
