# OpenSpec
https://github.com/Fission-AI/OpenSpec @ bf31e0b · Licence: MIT

OpenSpec treats a spec as a behavior contract: one observable requirement with concrete scenarios, not an implementation plan.

## Taken
- State each behaviour as one observable `MUST`/`SHALL` statement before choosing where it will be tested. `refs/src/OpenSpec/docs/writing-specs.md` heading "What makes a good requirement" → `spec`

## Avoided
- Delta specs and archive folders describe a change lifecycle; jsmd's `spec` mode writes one disposable spec and routes durable facts to GLOSSARY.md or ADRs instead. `refs/src/OpenSpec/docs/concepts.md` headings "Delta Specs" and "Archive"
