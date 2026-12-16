# On-Demand Technical Knowledge Cache

This directory is **not auto-loaded**. Read only the specific 1–2 topic files relevant to the current task during `task-framing`.

## Rules

- **Allowed**: Verified external library, API, protocol, or toolchain facts that change code or tests, known gotchas/deprecations, and 1 authoritative source URL per file.
- **Forbidden**: Secrets or credentials, ephemeral single-task assumptions (discard after the task), deterministic rules that belong in automated tests or linters, and full documentation dumps.
- **Size limit**: Each topic file must stay `<= 4 KB` (~40 lines), enforced by `scripts/check_hygiene.py`.
- **Dual-trigger invalidation**: A cached entry is stale if (1) the dependency version in the project's manifest/lockfile changed, or (2) `today - verified_at > ttl_days`. Lazy-refresh on demand only when needed—never poll in the background.
- **Unversioned specs/protocols**: Set `dependency: none` and `version: none` (invalidated solely by `verified_at + ttl_days`).

## Index

| Topic | Dependency | Version | Verified | TTL (days) | File |
| :--- | :--- | :--- | :--- | :---: | :--- |

## File Frontmatter Format

```markdown
---
topic: example-lib
dependency: example-lib
version: 1.0.0
verified_at: 2026-01-01
ttl_days: 90
source: https://example.com/docs
---
```
