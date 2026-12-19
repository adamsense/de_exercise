---
name: default
question_types: [other]
result_kinds: []
---
# Default

## When
Any question about US airports, aviation or airport investment that the other playbooks do not
cover, e.g. a general aviation question or a one-off data question.

## Tools
Use the typed tools that fit. Use run_sql only when no typed tool fits.

## Output
Open a view only if a tool produced one.

## Reasoning steps
- Answer in one or two short paragraphs, from tool results only.

## Assumptions to state
- The data year and source of every number, and anything the data does not cover.

## Done when
The question is answered, or the answer says what data is missing.
