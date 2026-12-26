# Upstream Hermes v1.1.1 vs Liaq — comparison and selective recommendations

**Snapshot:** 2026-12-26 (UTC)  
**Upstream:** `NousResearch/hermes-agent`  
**Liaq:** `KaiKie-labs/liaq-agent`, branch `main`  
**Scope:** newest stable upstream release vs Liaq, with selective porting candidates. This is a research report, not a merge request. It is published before any production source change.

---

## 1. Verified baseline

### 1.1 Upstream

| Item | Value |
|---|---|
| Newest stable release | **Hermes Agent v1.1.1** |
| Tag | `v1.1.1` |
| Commit | `4f19896848cf7d09d934ec99c12f1c2e6c7de6ec` |
| Published | 2026-12-24T20:49:16Z |
| Previous stable | **v1.1.0** |
| Previous commit | `064c0c9df2d1df27a813b5978bcd11fd757dcb2d` |
| Previous published | 2026-12-23T20:36:48Z |
| Release window | 275 non-merge commits, 45 merged PRs, 30 closed issues, 604 changed files (+46,447 / −4,354) per the v1.1.1 release notes |
| Compare API result | 275 commits; 300 files returned by the compare endpoint (its 300-file cap), so the release-note count of 604 is the fuller file count |

The v1.1.1 release notes describe the window as mostly mobile sign-in plus a roll-up of 45 PRs across desktop, CLI, Docker, and cloud. The notes explicitly say that full curated notes for the whole v1.1.0→v1.1.1 window ship with v1.2.0. This report therefore treats the window as the candidate pool and does not rely on the release notes alone; each candidate below was checked against source and commit patches.

### 1.2 Liaq

| Item | Value |
|---|---|
| Default branch | `main` |
| HEAD | `b68bacdee806a4d330fa9e1b7ebed5679b103778` |
| Commit date | 2026-12-25T13:57:30Z |
| Subject | `docs: prepare Liaq for public publication` |
| Worktree | clean |
| History shape | one squashed publication commit; no usable upstream ancestry in the public clone |
| Open PRs | #12 `swarm/atlas-core`, #5 `swarm/forge-tools`, #4 `swarm/coordination-status`, #3 `desktop/windows10-nsis-installer` |

Liaq is **not** a v1.1.1 checkout. A tree comparison against upstream v1.1.1 (excluding `.git`, `node_modules`, `__pycache__`, and `*.pyc`) found **7,874 shared paths that differ** and **2,155 paths present on only one side** (mostly Liaq-only `tests/`, `apps/`, and `contributors/`, plus a few upstream-only modules). Runtime-only differences include `agent/` 279 files, `gateway/` 239, `hermes_cli/` 511, `tools/` 150, and `providers/` 4.

The divergence is not only v1.1.1 patch-level work: Liaq predates several upstream refactors and fixes. Concrete evidence:

- No `agent/turn_identity_projection.py`; `agent/compression_facade.py` uses a plain `copy.deepcopy` snapshot and has no hard-deadline parameter.
- No `hermes_cli` `_reply_before_card` / `_flush_streamed_reply` hook; `gateway_agent._pump` returns directly on `message.complete` without flushing a streamed reply.
- `agent/checkpoints/manager.py` has `_ref_tip` but not `_ref_tip_and_tree`, `_staged_changes`, `_write_clean_tree`, or the tree-keyed clean-exclude cache; its `_take` treats a non-128 ref lookup failure as “no ref” and uses a fixed 40-character zero OID on the first update.
- `tools/skills_tool.py` uses a catalog/locate flow and has no `_NAME_STAT_CACHE`, `_settled_stamp`, or `_dir_listing` transient-retry logic.
- `agent/subagents/background.py` drops `_context`, `_finished_children`, and `_abandon_fn` in `_finalize`, but Liaq's records do not expose the upstream `_children` / `_release_child` / `_never_started` / `_unit_limit` keys.

We do **not** assert a specific upstream base tag. Liaq's public history is a single squashed publication commit, so exact ancestry is not recoverable from the repository. The source-level evidence above is sufficient to show that Liaq is older than v1.1.1 and that several v1.1.1 fixes are missing.

### 1.3 Method

1. Queried the GitHub releases API for the latest stable release and its metadata.
2. Queried commits and compare data for `v1.1.0...v1.1.1`.
3. Cloned upstream `v1.1.0` and `v1.1.1` shallowly and downloaded candidate commit patches.
4. Compared Liaq `main` against both trees with `diff -rq`, excluding generated caches, and inspected the differing runtime directories.
5. Read the relevant Liaq implementations directly and matched them to upstream patches.
6. Classified each candidate from source evidence, not release-note wording alone.

Commands used (representative):

```bash
gh api repos/NousResearch/hermes-agent/releases/latest
gh api 'repos/NousResearch/hermes-agent/commits?sha=v1.1.1&per_page=100'
git clone --depth 1 --branch v1.1.1 https://github.com/NousResearch/hermes-agent.git /root/upstream-hermes
diff -rq --exclude=.git --exclude=node_modules --exclude=__pycache__ --exclude='*.pyc' \
  /root/upstream-hermes /root/liaq-agent
curl -L https://github.com/NousResearch/hermes-agent/commit/<sha>.patch
```

---

## 2. Classification key

- **ALREADY PRESENT** — Liaq has equivalent functionality, possibly under a different name/structure.
- **PARTIALLY PRESENT** — Liaq has some but not all of the behavior.
- **MISSING** — Liaq does not have the behavior.
- **NOT APPLICABLE** — it does not fit Liaq's architecture or this assignment's boundaries (for example, Electron desktop or Windows installer work owned by another session).

A classification is a starting point for a recommendation, not an automatic port instruction. Each row also records the compatibility and maintenance view.

---

## 3. Candidate comparison

| ID | Upstream source | Improvement and problem | Liaq today | Class | Compatibility / cost | Recommendation |
|---|---|---|---|---|---|---|
| C01 | v1.1.1 mobile sign-in fix; PR #175946 and commits `bce61fb7a`, `2f5da23dd`, `9279bf4b7`, `ddd77ab9b`, `c2ccec3dd`, `4f1989684` | Mobile apps sign in against a v1.1.0 gateway; login id must come back in a response header, not only the body. | No `login_id` handling in Liaq's `gateway/` or `agent/`. Liaq has desktop/mobile surfaces, but this assignment excludes desktop/mobile work. | **NOT APPLICABLE** to this non-desktop assignment | Desktop/mobile auth contract; would duplicate the desktop session's scope. | Do not port here. Keep with the desktop/mobile owner. |
| C02 | `5d718c23e`, `1e24bd8c2`, `02a226670`, `f65360efe` (checkpoints) | Checkpoint correctness: fail closed when a ref lookup fails instead of treating it as “no ref”; use the store's hash width for the first `update-ref` zero OID; re-stat preflight-flagged files before dropping them; detect late oversize with the same on-disk predicate as safe restore; skip empty/clean takes without writing a tree. | `_take` uses `rev-parse --verify` with `{128}` and treats failure as no ref; first update uses `"0" * 40`; drops oversize without re-stat; writes/commits before a clean/empty check in some paths; no `_staged_changes`/`_write_clean_tree`/`_still_oversize`; no tree-keyed clean-exclude cache. | **MISSING** (core). The `_ref_tip` helper in `02a226670` is **NOT APPLICABLE** because Liaq already has `_ref_tip` in a different form. | Python-only, no new deps. Core checkpoint logic; moderate complexity; high regression value if tests are added. | **Rank 1 — implement.** Port the final upstream logic, excluding the clean-exclude tree key (Liaq has no such cache). Add SHA-256, fail-closed ref, late-oversize, empty-take, and clean-take tests. |
| C03 | `148868f59`, `5917c83e5`, `a154bdb57` (CLI stream flush) | Credit notices must print outside the reply box when a streamed reply ends without a newline; turn-end flushes must be guarded and non-complete exits flushed; abandoned turns must not duplicate the last line; serialize flushes with a CLI lock, nonblocking only for the abandoned turn. | `_flush_stream()` is zero-argument; `_chat_settle_turn` calls it unconditionally; there is no `_reply_before_card` or `_flush_streamed_reply`; `_pump` returns on `message.complete` without flushing. | **MISSING** | Python-only, no new deps. CLI display/flush path; moderate complexity; lock/abandoned semantics need focused tests. | **Rank 2 — implement.** Adapt the upstream hook/lock to Liaq's mixin and gateway call sites. Add tests for lock/nonblocking, abandoned turn, `message.complete`, and non-complete exit. |
| C04 | `19f10c264`, `4a0114390`, `869f82487` (skills stat cache/perf) | Avoid rereading unchanged SKILL.md files via a declared-name stat cache; harden Windows `st_file_attributes`, 300 s monotonic TTL, and transient `scandir` failures. | `tools/skills_tool.py` uses `_skill_catalog`/`locate_skill` and a directory-signature memo; it has no `_NAME_STAT_CACHE`, `_settled_stamp`, or `_dir_listing`. The upstream cache is tied to a different lookup implementation. | **MISSING, but NOT A DIRECT PORT** — architecture mismatch | Adding the upstream cache would require adapting it to Liaq's candidate collection and catalog invalidation. Medium-to-high complexity for an optimization. | Do not port wholesale. Revisit separately if Liaq's skill lookup shows a measurable reread problem. |
| C05 | 20+ skills revocation commits in the window (lock ownership, revocation matching, hidden-row/picker behavior) | Revoke skills through the hub lock that owns each install, match revoked installs robustly, keep revoked rows as notices, and avoid download/timeout failures. | No skill revocation/lock integration in Liaq's `tools/skills_tool.py`, `agent/skill_utils.py`, or `agent/skill_commands.py`. | **MISSING** | Security-sensitive, broad surface (lock, UI, pickers, sessions). High value, but not a small port. | Defer to a dedicated security PR with hub-lock review. Do not bundle with runtime fixes. |
| C06 | `90f80f59a` (delegation finished unit) | A terminal delegation row stays listed for status but must stop holding the call's child/credential/slot references; drop execution-only keys once terminal. | `_finalize` drops `_context`, `_finished_children`, and `_abandon_fn`, but Liaq's records do not expose `_children`, `_release_child`, `_never_started`, or `_unit_limit`. | **PARTIALLY PRESENT / NOT APPLICABLE AS-IS** | The production hunk is small, but the upstream test depends on a record shape Liaq does not use. | No blind port. Verify memory behavior separately; if the keys are introduced later, add the drop then. |
| C07 | `8ff9cdcb8`, `e0c7df23c`, `58e78c4e3`, `7f3760133`, `8fb4ff48f`, and related delegation commits | Fan-out durability/settlement: never report part of a call as its durable outcome; settle accepted tasks once; release queued children on forced stalls; charge timed-out spend once; refuse unreadable limits; do not attribute unindexed batch entries to task 0. | Liaq has `agent/subagents/{batch,waves,background,registry,results}.py` and concurrency controls, but the specific settle-once/partial-durable/unreadable-limit fixes are not present in the inspected code. | **MISSING** (partial) | Large, interlocking runtime refactors; high regression surface. | High reliability value, but a follow-up PR with focused tests. Do not bundle with checkpoint/CLI work. |
| C08 | `fcd7f458e`, `6ab54b25d`, `4e5d89a63`, `bfd01b176`, and related prompt-cache commits | Keep prompt-cache miss explanations tied to the chat/request; carry the miss ledger across workers/rotation; explain rebuilds after manual compression. | `agent/prompt_cache_lifecycle/` exists, but the held miss ledger, rotation-following, and compression-carried state behavior are not present in the inspected code. | **MISSING / PARTIAL** | Cache semantics and accounting; high complexity and easy to regress. | Not ported. Monitor; consider a dedicated prompt-cache PR with ledger tests. |
| C09 | `a157c8674`, `4bd4e376f`, `3552f7281`, `ce69b19d5`, `0e199e575` (compression) | Count the reply's real output cap before skipping compaction; make a plugin lowering one request's cap not shrink the next reserve; keep the lean log/tail within budget; bound local summary token target. | Liaq has compression and `conversation_compression_deadline.py`, but no hard-deadline plumbing, `WorkerSnapshot`, or `turn_identity_projection`; `compression_facade.py` lacks `hard_deadline`. | **PARTIALLY PRESENT** | Depends on new runtime APIs; porting partially would be incoherent. | Not ported. Revisit after the compression runtime contract is aligned. |
| C10 | `fix(update)` HACORE-893 commits (listener/lease FDs, isolated listener switch, stale listener checks) | Harden update/listener switching: verify lease FDs, never switch a listener that changed since pause, never report a switch without the gateway reply, name the kept isolated gateway. | Liaq has update modules (`hermes_cli/update_*`), but no inspected equivalent of the listener-switch hardening. | **MISSING** | Updater/daemon internals; moderate-to-high risk; environment-specific. | Follow-up, not in this PR. |
| C11 | Many desktop commits (cache-miss drilldown, pane shortcuts, preview find/select-all, live subagent ordering) | Desktop UX and debugging improvements. | Liaq has an Electron desktop app, but this assignment explicitly excludes desktop/Electron work. | **NOT APPLICABLE** | Desktop session owns this. | Do not port here. |
| C12 | Linux AppImage update rollback protection | Rollback protection for Linux AppImage updates. | Liaq's desktop/installer path is out of scope for this assignment. | **NOT APPLICABLE** | Installer/desktop session. | Do not port here. |
| C13 | Release-note item: choice of browser and profile for real-profile browsing | Let users choose a browser/profile for real-profile browsing. | Liaq has persistent browser profiles (`browser/desktop_profile.py`, `browser/launcher.py`, `browser/session_real_profile.py`, `browser/real_profile_logins.py`) and a real-profile snapshot/login flow. | **ALREADY PRESENT (different surface)** | Liaq's configuration/UX surface differs; no obvious missing core capability. | No port. Validate product-level parity separately if a specific workflow is missing. |
| C14 | Release-note item: video/audio files stay available on later turns | Media attachments remain available across turns. | Liaq has media replay/restore paths (`agent/image_replay.py`, gateway media restore, `agent/managed_worker.py` attachment restore) and image/audio conversion paths. | **ALREADY PRESENT / PARTIAL** | Core media handling exists; exact upstream retention behavior was not exhaustively diffed. | No port. Validate the specific video/audio retention case if it is a reported gap. |
| C15 | Release-note item: large subagent fan-outs queue in a rolling window with a spend ceiling | Bounded rolling queue and spend ceiling for large fan-outs. | Liaq has batch/wave execution, concurrency caps, and result-budget controls; a rolling-window/spend-ceiling implementation matching upstream was not evidenced. | **PARTIAL** | Delegation runtime; substantial if ported. | Not ported. Follow-up with C07. |

---

## 4. Ranked recommendations

### Rank 1 — Checkpoint integrity (C02)

**Why first:** Checkpoints are a user-facing recovery mechanism. The upstream fixes address concrete correctness and safety failures: a failed ref lookup being treated as “no ref” could allow overwriting history; a fixed 40-character zero OID breaks SHA-256 stores; late oversize handling can disagree with safe restore; and an empty/clean take can write a needless tree. These are core reliability and correctness issues, not cosmetic UX.

**What upstream changed:** `5d718c23e` introduces `_ref_tip_and_tree` and a tree-keyed clean-exclude cache, plus a late-oversize `ls-tree -l` path. `1e24bd8c2` replaces the late `ls-tree -l` path with an on-disk re-stat of the paths the take actually lists, adds `_staged_changes` and `_write_clean_tree`, skips empty/clean takes, and uses a hash-width zero OID. `02a226670` only restores a `_ref_tip` compatibility helper in the upstream refactor.

**Liaq adaptation:** Port the final logic, not the intermediate clean-exclude change. Liaq already has `_ref_tip`, `_exceeds_size_cap`, `_oversize_paths_for_staging`, and `_drop_oversize_from_index`; the port adds `_ref_tip_and_tree`, `_staged_changes`, `_write_clean_tree`, `_still_oversize`, and uses a hash-width zero OID. Liaq has no clean-exclude cache, so that part is intentionally omitted.

**Files:** `agent/checkpoints/manager.py`; tests in `tests/agent/checkpoints/test_checkpoint_manager.py`.

**Tests:** SHA-256 repository first checkpoint; ref lookup failure aborts the take; late-grown file is dropped by the on-disk predicate; empty take skips; clean take skips; existing checkpoint suite.

**Risk:** Core checkpoint logic. Mitigation: keep the change focused on `_take` and its helpers, preserve existing public behavior, run the full checkpoint test module, and add regression tests for each upstream fix.

### Rank 2 — CLI stream flush (C03)

**Why second:** The bug is user-visible and reliability-relevant: credit notices can land inside the reply box, an abandoned turn can duplicate the last line, and a paint error can skip prompt receipts. The fix is contained in the CLI streaming/settle path and does not change agent behavior.

**What upstream changed:** `148868f59` flushes at `message.complete` through a new `_reply_before_card` hook. `5917c83e5` adds a per-CLI flush lock with blocking/nonblocking semantics, guards turn-end flushes, flushes owned non-complete exits, and wraps the flush so paint errors cannot discard the turn result. `a154bdb57` narrows the nonblocking case to the abandoned turn only.

**Liaq adaptation:** Add a keyword-only `blocking` parameter and a per-instance lock to `CLIStreamMixin._flush_stream`; add `_reply_before_card` and `GatewayAgent._flush_streamed_reply`; call the latter on `message.complete` and on owned non-complete exits; pass `blocking=False` only when the abandoned turn is the current turn in `_chat_settle_turn`. Preserve zero-arg compatibility for subclasses/tests.

**Files:** `hermes_cli/cli_stream_mixin.py`, `hermes_cli/cli_chat_turn_mixin.py`, `hermes_cli/gateway_agent.py`; tests under `tests/hermes_cli/`.

**Tests:** flush lock/nonblocking behavior; abandoned turn does not block/duplicate; `message.complete` flushes before the receipt; owned non-complete exit flushes; paint error does not discard the result; existing CLI/stream tests.

**Risk:** Display/flush lock ordering. Mitigation: keep the lock around the existing flush body only, never around I/O that can re-enter the flush, and test both blocking and nonblocking paths.

### Rank 3 — Delegation fail-closed limits (C07 subset)

**Why:** Refusing a fan-out whose limits cannot be read, and not attributing an unindexed batch entry to task 0, is a fail-closed safety improvement. It prevents a malformed configuration from producing misleading partial results.

**Why not now:** The broader delegation cluster includes interlocking settlement, durable-outcome, and queue-release changes. Porting only the limits check would leave the surrounding invariants inconsistent. Recommend a dedicated delegation PR after the checkpoint/CLI work lands.

### Rank 4 — Skills revocation (C05)

**Why:** Revocation is security-sensitive and the upstream work is broad (lock ownership, matching, hidden rows, picker behavior). It is high value but not a small, isolated port.

**Why not now:** It needs hub-lock/UI review and a dedicated security test plan. Bundling it with runtime fixes would make review and rollback harder.

### Rank 5 — Skills stat cache (C04)

**Why:** The upstream work improves lookup performance and Windows/transient-error behavior. However, Liaq's `tools/skills_tool.py` uses a different catalog/locate architecture, so the upstream cache is not a drop-in.

**Why not now:** Revisit after measuring Liaq's skill-lookup reread behavior. A targeted invalidation fix may be cheaper than porting the whole cache.

### Not ported

- C01 mobile/desktop sign-in: desktop/mobile owner.
- C06 finished-unit cleanup: Liaq's record shape differs; no blind port.
- C08 prompt-cache ledger: complex cache semantics; separate PR.
- C09 compression hard deadline: depends on new runtime APIs; not incoherent to port partially.
- C10 update/listener hardening: updater internals; follow-up.
- C11/C12 desktop/installer items: explicitly out of scope.
- C13/C14: Liaq already has the core browser/profile and media-replay capabilities; no port.
- C15: partial; follow with delegation work.

---

## 5. Implementation scope for this assignment

The implementation PR will contain **C02 and C03 only**:

1. **C02 — Checkpoint integrity** in `agent/checkpoints/manager.py`, with regression tests in `tests/agent/checkpoints/test_checkpoint_manager.py`.
2. **C03 — CLI stream flush** in `hermes_cli/cli_stream_mixin.py`, `hermes_cli/cli_chat_turn_mixin.py`, and `hermes_cli/gateway_agent.py`, with focused tests under `tests/hermes_cli/`.

No Electron, Windows installer, desktop UI, branding, dependency, or product-identity changes. No new dependencies. No merge to `main`. The implementation will be on a separate branch and will reference this report.

---

## 6. Evidence and reproduction

- Upstream release: `gh api repos/NousResearch/hermes-agent/releases/latest` → `v1.1.1`, `4f19896848cf7d09d934ec99c12f1c2e6c7de6ec`, `2026-12-24T20:49:16Z`.
- Upstream window: `gh api repos/NousResearch/hermes-agent/compare/v1.1.0...v1.1.1` → `ahead_by: 275`; the compare endpoint returns 300 files (cap), while the release notes state 604.
- Liaq HEAD: `git rev-parse HEAD` → `b68bacdee806a4d330fa9e1b7ebed5679b103778`.
- Tree comparison: `diff -rq` excluding `.git`, `node_modules`, `__pycache__`, `*.pyc` → 7,874 differing shared paths and 2,155 one-side paths; runtime counts as listed in §1.2.
- Candidate patches: downloaded from `https://github.com/NousResearch/hermes-agent/commit/<sha>.patch` and inspected file-by-file.
- Liaq implementations: `agent/checkpoints/manager.py`, `hermes_cli/cli_stream_mixin.py`, `hermes_cli/cli_chat_turn_mixin.py`, `hermes_cli/gateway_agent.py`, `tools/skills_tool.py`, `agent/subagents/background.py`.

---

## 7. Remaining risks and limitations

- **No native Windows execution.** This environment is Linux. Checkpoint and CLI behavior on Windows is reasoned from code and upstream tests, not executed. The skills stat cache fix is explicitly Windows-sensitive; that is one reason it is not ported wholesale here.
- **No GitHub Actions validation.** Per the user's instruction, build/test/validate work is local. CI status is not claimed as evidence.
- **Test scope.** Targeted modules and new regression tests are the evidence; a full-repo test run may be too broad and is not claimed unless run.
- **Version skew.** Liaq's single-commit history makes upstream base tracking hard. Future ports should record the upstream tag/commit and re-run the tree diff before applying.
- **Checkpoint refactor risk.** The change touches the take path. The mitigation is a focused diff, preserved public behavior, and the existing checkpoint suite plus new regressions.
- **CLI lock risk.** The lock must not be held across re-entrant display calls. The implementation will keep the lock around the existing flush body and test reentrancy/abandoned paths.
