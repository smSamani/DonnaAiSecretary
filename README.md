# JobHuntingAiSecretary V3

## V3 Clean-Agent Direction
This is a clean V3 build of the Ai Secretary project.
**Rule:** No V1 fallback path is allowed. The architecture must strictly follow the V3 design.

## Architecture Summary
- **Telegram Transport**: Handles receiving and sending messages only.
- **JobHunter Agent**: Central orchestration, tool selection, and policy enforcement.
- **Memory Manager**: Resolves context (explicit > working > semantic).
- **LangGraph**: Workflow engine for stateful execution, interrupts, and checkpoints.
- **PostgreSQL**: Business source of truth for structured data.
- **pgvector**: Semantic memory.

## Setup
Please refer to the [Local Runbook](docs/LOCAL_RUNBOOK.md) for step-by-step instructions on setting up your local environment, database, and running the agent.

## Beta Scope
V3 beta includes:
- Telegram text input.
- JobHunter Agent.
- Memory Manager.
- Core tools (Read application memory, Save note, Create reminder, Mark reminder done).
- PostgreSQL business DB + Semantic chunks schema.
- LangGraph checkpoints and interrupts.
