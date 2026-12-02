# PR Draft: Keep three harness comments off the comment-audit ratchet

**Range:** `main..HEAD`

**Spec waiver:** hotfix

## What Problem This Solves

v1.5.6 rewrote three comments so `classify_comment` flags them. Product installs copy those lines, and bip39lab's pin test then fails.

1. `scripts/check_stale_agent_config.py` said `removed` (history).
2. `scripts/retro_job.py` said `instead of` (history).
3. `scripts/night_shift_all_lib.py` said `TODO` with no owner (todo).

## Why This Change Was Made

The notes now state the constraint without those words. A regression test reads the three lines from the tree and requires `classify_comment` to return None.

## User Impact

The next product install does not bring back comments that raise an empty-floor comment audit.

## Evidence

- `python3 -m pytest tests/test_comment_audit.py::TestJustificationAudit::test_shipped_harness_notes_stay_off_the_ratchet`
