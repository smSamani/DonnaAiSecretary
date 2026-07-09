# V3 Beta Acceptance Criteria

V3 beta is acceptable only when all items below are true.

## Architecture

- [ ] No V1 runtime path exists.
- [ ] No legacy fallback is used.
- [ ] Telegram handlers are transport-only.
- [ ] JobHunterAgent owns routing/tool selection.
- [ ] Tool Registry controls available actions.
- [ ] LangGraph handles stateful workflows and interrupts.
- [ ] PostgreSQL is business source of truth.
- [ ] LangGraph checkpoints are workflow state only.

## Memory

- [ ] Memory Manager exists.
- [ ] Context Resolver exists.
- [ ] Working Memory exists.
- [ ] Conversation Timeline exists.
- [ ] Business Memory exists.
- [ ] Semantic Memory schema exists.
- [ ] Action History exists.
- [ ] Explicit company beats active context.
- [ ] Reply context is supported.

## Core Features

- [ ] Save application note works.
- [ ] Read application memory works.
- [ ] Create reminder with explicit time works.
- [ ] Missing reminder time triggers interrupt.
- [ ] Reminder confirmation works.
- [ ] Mark Done works.
- [ ] List open applications works.
- [ ] List reminders works.

## Safety

- [ ] Writes are idempotent.
- [ ] Duplicate reminder confirmations do not duplicate reminders.
- [ ] Duplicate save actions do not duplicate notes.
- [ ] Destructive actions are confirmation-ready.
- [ ] Secret scan passes.
- [ ] User-facing errors are safe.

## Telegram UX

- [ ] Clean cards are returned.
- [ ] Buttons work.
- [ ] Callback payloads are compact and safe.
- [ ] Temporary messages can be edited/deleted.
- [ ] Final results are new messages/cards.
- [ ] Reply context is preserved.
- [ ] Output is English by default.

## Tests

- [ ] Context switch tests pass.
- [ ] Idempotency tests pass.
- [ ] DB smoke tests pass.
- [ ] Graph interrupt/resume tests pass.
- [ ] Telegram integration tests pass.
- [ ] Presentation tests pass.
- [ ] E2E beta scenarios pass.
- [ ] `scripts/run_all_debug_checks.py` passes.
