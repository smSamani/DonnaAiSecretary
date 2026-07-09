# Backup and Recovery

This document details the backup strategy, data architecture distinctions, and recovery procedures for JobHuntingAiSecretary V3.

## What to Back Up

It is crucial to understand the distinction between the two types of state in V3:

1. **Business Truth = PostgreSQL business tables.**
   This includes jobs, applications, notes, reminders, and the action history (timeline). This is the absolute source of truth and must be backed up securely and regularly.
   
2. **Workflow State = LangGraph checkpoints.**
   This includes the conversational thread state, in-flight tool calls, and pending interrupts (e.g. waiting for a user to confirm a reminder time). 

If checkpoints are lost, users might have to restart their current interaction or repeat a prompt, but their *saved business data* (reminders, notes) remains perfectly intact.

## PostgreSQL Backup

Use `pg_dump` to create logical backups of the database. For automated environments, consider a tool like `pgBackRest` or cloud-provider native snapshots (e.g., RDS Automated Backups).
```bash
pg_dump -U <user> -h <host> -F c -f aisecondary_backup.dump aisecondary
```

## PostgreSQL Restore

To restore the logical backup to a new or existing database:
```bash
pg_restore -U <user> -h <host> -d aisecondary -1 aisecondary_backup.dump
```

## pgvector / Semantic Memory Notes

The `pgvector` extension must be installed on the target Postgres server *before* running `pg_restore`.
If vectors are corrupted or missing, the semantic memory functionality may fail. Fortunately, since the original text is preserved in the business tables, you can regenerate the vectors if necessary.

## Semantic Memory Regeneration

If the vector database is wiped or you change embedding models:
1. Ensure the PostgreSQL extension `vector` is enabled.
2. Re-run an administrative script (to be provided in a future sprint) that loops through all `TimelineEvent` or `ApplicationNote` records.
3. Pass the text to the configured `EMBEDDING_MODEL`.
4. Update the `embedding` vector column for each record.

## Action History Audit

The `TimelineEvent` table acts as an append-only audit log of all significant interactions (turn types like `save_note`, `create_reminder`, `reminder_action`). 
During an incident investigation, query this table to understand what actions the bot took and what context it was using.

## Conversation Timeline Recovery

If a user reports that the bot is confused or stuck in a loop, you can safely wipe their LangGraph thread checkpoints. This will force the agent to start a fresh interaction state without deleting any actual saved notes or reminders. 

## LangGraph Checkpoint Cleanup

Over time, LangGraph checkpoints can grow large. Since they are transient workflow states, they can be pruned periodically. 
- You can delete rows in the checkpoint table that are older than 30 days without impacting the business truth.
- *Caution:* Only delete checkpoints if the workflow state is no longer active.

## Disaster Recovery Checklist

1. Identify the scope of the incident (Code issue? DB corruption? Loss of instance?).
2. Re-provision infrastructure if necessary.
3. Install the database and enable `pgvector`.
4. Restore the latest clean database backup.
5. Deploy the V3 application using environment variables. (Do not fallback to V1 architecture).
6. Verify `/health` or check the logs.
7. Run tests or a smoke check.
8. Start the bot poller.
