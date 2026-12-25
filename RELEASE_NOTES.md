# Liaq Release Notes

## Current release state

- **Repository:** `KaiKie-labs/liaq-agent`
- **Default branch:** `recovery/codespace-4j4gwjp697qr2qg55` (owner is configuring `main` as default separately)
- **`main` branch:** `81cff7429d9fb81486975033da39c4ee5de8ec46`
- **Product:** Liaq by KAIKIE, built on the Hermes Agent runtime by Nous Research

## Latest merged change — PR #1

**Merged:** PR #1 — `fix(ci): bound process-group teardown so a pipe-holding descendant cannot crash the runners`

- **Merge commit:** `81cff7429d9fb81486975033da39c4ee5de8ec46`
- **Merge parents:** `99b625f87b` (main tip) + `a45794cb6a` (PR head `review/recovery-publication-blockers`)
- **Author:** KaiKie <help.viiihd@gmail.com>
- **Merged:** 2026-12-25

This change bounds process-group teardown so that a descendant process holding a pipe open can no longer crash the CI runners. It is a CI/runner robustness fix; it does not change agent runtime behavior, installation logic, dependencies, or architecture.

## Version

Version metadata is not yet settled for the Liaq product line:
- `pyproject.toml`: `version = "0.0.0"`, author `Nous Research` (upstream Hermes Agent)
- `package.json`: `version = "1.0.0"`, name `hermes-agent`

No release tag has been cut for Liaq yet. Do not interpret either number as a published Liaq release version. The repository owner should settle product versioning before the first Liaq release.

## What this release is not

- Not a newly invented orchestration engine — Liaq is a local-first, BYOK agent runtime based on the Hermes Agent codebase.
- No AGI capabilities are claimed.
- No performance figures, security guarantees, or compatibility claims are made beyond what the repository documents.

## Attribution

Liaq is built on the Hermes Agent runtime, an open-source agent framework developed by Nous Research. The upstream MIT license and its copyright notice (`Copyright (c) 2025 Nous Research`) are preserved in `LICENSE`, including the third-party credentials/fork notice. Liaq is a separate end-user product developed by KAIKIE.

## Next steps for publication

1. Repository owner sets `main` as the default branch (administrator action).
2. A release tag is cut and versioning is settled for the Liaq product line.
3. The default branch is switched to `main` and release notes are tagged to the release commit.
