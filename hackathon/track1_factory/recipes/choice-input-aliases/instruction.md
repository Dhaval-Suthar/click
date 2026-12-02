# Add canonical-returning aliases to `click.Choice`

Implement an optional `aliases` argument for `click.Choice`. It must be a mapping from alternate input strings to canonical values already present in `choices`. For example, `Choice(["standard", "express"], aliases={"std": "standard"})` must accept `"std"` but return `"standard"` from parameter conversion, so command callbacks continue to receive canonical values.

Preserve Click's existing normalization semantics. Normalize alias inputs with `Choice.normalize_choice`, so case sensitivity and `Context.token_normalize_func` affect aliases exactly as they affect choices. With `case_sensitive=True`, differently-cased aliases are not interchangeable; with `False`, they are case-folded.

Reject aliases whose targets are not declared choices with a deterministic `ValueError`. Also reject normalized collisions between an alias and any canonical choice, or between aliases. Collision detection must account for the active context normalizer and case-sensitivity setting; report such an ambiguity as a Click parameter conversion error rather than silently choosing one mapping. The result must not depend on the insertion order of the aliases mapping.

Do not change existing behavior for `Choice` instances that do not specify aliases. Keep the change focused on `Choice`; no task packaging files or runner scripts are needed.
