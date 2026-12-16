# Issue Ledger Guide

When tracking lightweight issues in-repo, keep a single source of truth:

- `active/`: in-progress issues or lightweight specs, e.g., `0001-short-topic.md`.
- `archived/`: completed issues; append a 2–3 line final outcome and commit/PR reference when moving.

Pure doc archival is `T0` / `L0`: run `python3 scripts/check_hygiene.py` without re-running full builds.
