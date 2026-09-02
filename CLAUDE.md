# Project instructions

## Comments

Keep comments minimal. Prefer readable code - clear names, small functions, explicit
values - over explaining unclear code in prose.

Comment only what the code cannot say:

- external constraints and quirks: "vault rejects the long DID-derived name", "the
  connector 500s if you send both fields"
- why a non-obvious choice was made, when the obvious one is wrong
- units, encodings, orderings that are not visible at the call site

Do not comment:

- what the next line already says (`# create the participant context`)
- change history, ticket numbers, or what the code used to do
- obvious parameters, getters, plain data classes

Length: one or two lines. A docstring is one line unless there is a real quirk to
record. If an explanation needs a paragraph, it belongs in the module's README, with
the comment pointing there.
