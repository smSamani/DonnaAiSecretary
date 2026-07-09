# Sprint 17 Decisions

## Decision 001 - Launch Readiness Requires Server Evidence

DonnaGraph cannot be declared launch-ready from local tests alone.

Required evidence:

- server runtime version known;
- server dependencies installed safely;
- server debug checks pass;
- server secret scan passes;
- one-poller rule verified;
- DonnaGraph flag rollout is reversible;
- live beta acceptance script passes.

## Decision 002 - Use Official LangChain/LangGraph Docs Per Task

Every Sprint 17 task must begin with real-time official docs review.

The AI must not rely on prior knowledge for LangGraph persistence, interrupts, deployment, or observability behavior.

## Decision 003 - Feature Flag First

DonnaGraph must remain behind `USE_DONNA_GRAPH`.

The default must remain `false` until explicit controlled live beta enablement.

Rollback must be possible by setting `USE_DONNA_GRAPH=false` and restarting the single V3 poller.

## Decision 004 - No Launch Verdict Without Rollback Gate

The final verdict cannot be `LAUNCH READY` unless rollback is documented and tested.

If live beta works but rollback has not been verified, verdict must be no higher than `LIVE BETA READY`.
