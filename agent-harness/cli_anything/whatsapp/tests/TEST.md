# Test plan

## Planned checks

- Python core tests cover phone/text validation, legacy drafts, pending and submitted receipts, atomic private file writes, cross-process locking, runtime discovery and safe subprocess arguments. Approximately 20 checks.
- Installed CLI tests cover help, JSON errors, offline status, draft creation/edit/show, dry-run, prepare URL, exportable package resources and clean data-directory isolation. Approximately 12 checks.
- Node tests use real SQLite files and an injected in-memory socket to exercise credentials, send receipts, duplicate IDs, conflicting content, uncertain sends, login/restart handling and connection failures. Approximately 12 checks.
- The installed doctor command imports the real locked Baileys package and opens the real SQLite backend in a clean user directory. Missing dependencies fail this gate.
- Release checks build wheel and sdist, install the wheel in a fresh virtual environment, run force-installed subprocess tests, inspect package contents and scan the release files for private paths and credentials.

## Live workflow

Pair an independent linked device with the user's phone. Reopen it from a new CLI process and verify authentication survives. A real send requires an explicit recipient and exact message from the user. Record this separately from mock-backed send tests.

## Results on 2026-11-28

macOS arm64 and Python 3.13.18. The 15 Node backend cases passed on both Node.js 24.22.3 and 26.13.1.

### Python core and installed CLI

```text
============================= test session starts ==============================
platform darwin -- Python 3.13.18, pytest-9.2.0, pluggy-1.7.0 -- <test-venv>/bin/python
cachedir: .pytest_cache
rootdir: <workspace>/outputs/cli-anything-whatsapp/agent-harness
configfile: pyproject.toml
plugins: platformdirs-4.14.9
collecting ... collected 36 items

outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_phone_validation PASSED [  2%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_text_validation PASSED [  5%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_url_encoding PASSED [  8%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_legacy_phone_draft_is_readable PASSED [ 11%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_same_content_keeps_submission_identity PASSED [ 13%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_editing_a_submitted_message_creates_new_intent PASSED [ 16%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_ambiguous_send_cannot_be_overwritten_by_edit[unknown] PASSED [ 19%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_ambiguous_send_cannot_be_overwritten_by_edit[sending] PASSED [ 22%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_ambiguous_send_cannot_be_overwritten_by_edit[None] PASSED [ 25%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_atomic_draft_permissions_and_round_trip PASSED [ 27%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_undo_redo_only_changes_draft_state PASSED [ 30%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_corrupt_draft_is_rejected PASSED [ 33%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_dry_run_never_calls_backend_or_changes_draft PASSED [ 36%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_request_id_is_durable_before_submission PASSED [ 38%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_unknown_result_is_rechecked_with_the_same_id PASSED [ 41%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_legacy_ambiguous_receipt_does_not_replay_through_new_backend PASSED [ 44%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_repeated_override_does_not_reset_receipt PASSED [ 47%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_profile_path_traversal_is_rejected PASSED [ 50%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_missing_node_has_actionable_error PASSED [ 52%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_old_node_is_rejected PASSED [ 55%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_prepare_dry_run_is_portable_and_does_not_start_process PASSED [ 58%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_failed_request_preserves_identity_for_retry PASSED [ 61%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_dry_run_rejects_empty_submission PASSED [ 63%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_core.py::test_windows_npm_wrapper_uses_node_script PASSED [ 66%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_help PASSED [ 69%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_draft_round_trip PASSED [ 72%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_offline_status_uses_isolated_home PASSED [ 75%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_dry_run_keeps_draft_unchanged PASSED [ 77%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_prepare_dry_run_exports_official_url PASSED [ 80%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_invalid_profile_has_json_error PASSED [ 83%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_unknown_option_has_json_error PASSED [ 86%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_backend_missing_is_actionable PASSED [ 88%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_concurrent_draft_edits_preserve_both_fields PASSED [ 91%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_default_invocation_opens_repl_and_accepts_exit PASSED [ 94%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_repl_persists_mutations PASSED [ 97%]
outputs/cli-anything-whatsapp/agent-harness/cli_anything/whatsapp/tests/test_full_e2e.py::TestCLISubprocess::test_repl_dry_run_does_not_leak_into_a_later_save PASSED [100%]

============================== 36 passed in 1.82s ==============================
```

### Node backend

```text
✔ doctor imports real Baileys and creates an actual SQLite database (76.325708ms)
✔ unpaired status returns needs_login without opening a socket (67.0995ms)
✔ credentials and signal keys survive a new Store instance (24.405334ms)
✔ a submitted request is replayed without another socket or send (36.585166ms)
✔ exact phone recipients are used without lookup or substitution (16.69925ms)
✔ a request ID with conflicting content fails before network access (19.352792ms)
✔ an uncertain send is recorded and never automatically submitted again (15.215583ms)
✔ a crashed in-flight request recovers as unknown (14.596791ms)
✔ re-pairing restart uses the updated persistent credentials (14.410084ms)
✔ logout preserves send receipts and removes authentication (11.346917ms)
✔ QR events from a status check request login without publishing a QR (10.05275ms)
✔ timeout during send remains unknown even when a late rejection arrives (57.113375ms)
✔ invalid input fails before connection creation (9.478875ms)
✔ a QR-linked account can reconnect when the optional registered flag stays false (11.189833ms)
✔ Unicode message limits count code points consistently with Python drafts (8.676208ms)
ℹ tests 15
ℹ suites 0
ℹ pass 15
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 1072.695583
```

### Real account checks

- Independent QR pairing succeeded.
- A new CLI process reconnected to the stored account without another QR. The final built wheel also reconnected to that account.
- The owner-authorized self-chat test was accepted by WhatsApp with a submitted receipt.
- A retry with the same UUID and an absent client-side receipt returned the same WhatsApp message ID. The SQLite send ledger contained one record.

### Distribution checks

- Isolated sdist and wheel builds completed.
- Wheel contents include the Node bridge, npm lockfile and packaged skill.
- The wheel installed in a separate virtual environment and imported from its site-packages directory. All 37 Python tests passed against the release wheel from outside the checkout after the publication fixes.
- Setup in a fresh data/cache directory installed the real Node dependencies. Doctor imported Baileys and verified SQLite. An unpaired status check returned needs_login.
- Twine metadata validation passed for both distribution files.
- Source scanning found no personal absolute paths or former application/port dependencies.

### GitHub publication validation

All six matrix jobs passed on Ubuntu, macOS and Windows with Python 3.10 and 3.13 and Node.js 24.22.3. Each job ran 37 Python tests, 15 Node tests, locked dependency setup, the real doctor check, distribution builds and Twine validation. The additional Python case covers piped REPL input under cp1252 encoding. [Successful workflow run](https://github.com/mcanerg/cli-anything-whatsapp/actions/runs/46138063876).

The initial workflow context error and Windows piped-REPL Unicode failure were corrected before publishing release assets. A rebuilt wheel passed all 37 Python tests in the isolated installed-wheel environment. Every bundled source file matched the checkout byte for byte.

### Coverage limits

Automated send failure cases use an injected socket. Live account pairing and sending were checked on macOS. The live test records WhatsApp acceptance and request replay behavior. Recipient delivery and read receipts are outside the exposed interface.
