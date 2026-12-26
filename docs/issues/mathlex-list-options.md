**Title:** IR schema rejects list options, so `core.format` and `core.option` cannot be used in a claim's derivation

`kernel/spec/prelude.md` defines `core.format` with `opts.names` as a list, `core.option` with `opts.choices` as a list, and `core.add_business_days` with list `calendar` and `weekend` options.

`schemas/common.v1.json` (`$defs.operation.opts`) allows only a text, a flag, an integer or a named data reference. An IR whose claim uses a list option is refused when the bundle loads: `matches 0 of 7 alternatives, not 1`.

Package definitions and rules are unaffected, because they are not validated against this schema. A named derivation in a package should work around it.

Suggested fix: allow an array of text in `opts`, and add a bundle vector with `core.format` in a claim's derivation.
