# langextract
https://github.com/google/langextract @ 23c3eba · Licence: Apache-2.0; no explicit local exceptions found.
Extraction and citation resolver with prompt validation and boundary-preserving chunking.

## Taken
- Disambiguate repeated mentions in extraction order while avoiding overlapping positions; if order is part of the contract, use it, and still signal cases that remain ambiguous. `langextract/resolver.py:1115-1133,1152-1162,1195-1224` → `cite`
- Validate prompt examples with the same acceptance criterion as real output: align expected extractions to each example text, preserve failure index/type, and decide whether inexact matches are errors. `langextract/prompt_validation.py:156-218,252-269` → `cite`
- Cut by text boundaries: preserve sentences and prefer internal newlines before cutting between tokens so the reader keeps the smallest interpretable unit. `langextract/chunking.py:458-498` → `cite`

## Avoided
- Do not treat configured segment size as a hard cap: a single token larger than the limit exits whole and above the configured size. `langextract/chunking.py:425-456`
