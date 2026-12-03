CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE TABLE IF NOT EXISTS jobs(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, company text NOT NULL, role text,
 status text NOT NULL DEFAULT 'tracked', details jsonb NOT NULL DEFAULT '{}',
 version integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(), deleted_at timestamptz,
 UNIQUE(owner,chat,id)
);
CREATE INDEX IF NOT EXISTS jobs_scope ON jobs(owner,chat) WHERE deleted_at IS NULL;
CREATE TABLE IF NOT EXISTS aliases(
 owner text NOT NULL, chat text NOT NULL, job_id uuid NOT NULL, alias text NOT NULL,
 PRIMARY KEY(owner,chat,job_id,alias),
 FOREIGN KEY(owner,chat,job_id) REFERENCES jobs(owner,chat,id)
);
CREATE TABLE IF NOT EXISTS events(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, job_id uuid NOT NULL,
 kind text NOT NULL, summary text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(owner,chat,job_id) REFERENCES jobs(owner,chat,id)
);
CREATE TABLE IF NOT EXISTS reminders(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, job_id uuid,
 task text NOT NULL, due timestamptz NOT NULL, status text NOT NULL DEFAULT 'pending',
 delivered_at timestamptz, lease_until timestamptz, attempts integer NOT NULL DEFAULT 0,
 version integer NOT NULL DEFAULT 1, FOREIGN KEY(owner,chat,job_id) REFERENCES jobs(owner,chat,id)
);
CREATE INDEX IF NOT EXISTS reminders_due ON reminders(due) WHERE status='pending' AND delivered_at IS NULL;
CREATE TABLE IF NOT EXISTS chunks(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, job_id uuid NOT NULL,
 source_id uuid NOT NULL, source_kind text NOT NULL, ordinal integer NOT NULL,
 content text NOT NULL, embedding vector(768), embedding_model text,
 UNIQUE(owner,chat,source_id,ordinal),
 FOREIGN KEY(owner,chat,job_id) REFERENCES jobs(owner,chat,id)
);
CREATE INDEX IF NOT EXISTS chunks_scope ON chunks(owner,chat,job_id);
CREATE INDEX IF NOT EXISTS chunks_lexical ON chunks USING gin(content gin_trgm_ops);
CREATE INDEX IF NOT EXISTS chunks_vector ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS turns(
 owner text NOT NULL, chat text NOT NULL, message_id text NOT NULL,
 role text NOT NULL, content text NOT NULL, case_id uuid, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(owner,chat,message_id,role),
 FOREIGN KEY(owner,chat,case_id) REFERENCES jobs(owner,chat,id)
);
CREATE TABLE IF NOT EXISTS approvals(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, request_id text NOT NULL,
 fingerprint text NOT NULL, action jsonb NOT NULL, status text NOT NULL DEFAULT 'pending',
 expires_at timestamptz NOT NULL DEFAULT now()+interval '30 minutes',
 created_at timestamptz NOT NULL DEFAULT now(), result jsonb,
 UNIQUE(owner,chat,request_id,fingerprint)
);
CREATE TABLE IF NOT EXISTS audit(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, action_id uuid NOT NULL,
 outcome text NOT NULL, action_type text NOT NULL, target_id uuid,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(action_id,outcome)
);
-- budget.reserved = committed spend + outstanding reservations (what the daily cap is checked against).
-- settled = measured spend reported by the provider; unknown_spend = reservations kept because the
-- real spend of a failed or usage-less call is unknown. Prices are operator settings, not verified.
CREATE TABLE IF NOT EXISTS budget(
 day date PRIMARY KEY, reserved numeric NOT NULL DEFAULT 0
);
-- Additive, idempotent upgrades for databases created by earlier versions.
ALTER TABLE budget ADD COLUMN IF NOT EXISTS settled numeric NOT NULL DEFAULT 0;
ALTER TABLE budget ADD COLUMN IF NOT EXISTS unknown_spend numeric NOT NULL DEFAULT 0;
-- Server-built review card content stored at stage time; approvals without it cannot be approved.
ALTER TABLE approvals ADD COLUMN IF NOT EXISTS preview jsonb;
-- Normalized (Arabic/Persian letter variants, ZWNJ, digits) copy of chunk text for lexical search.
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS content_norm text;
-- Cases offered as ambiguous candidates; a later request may select one explicitly.
CREATE TABLE IF NOT EXISTS candidates(
 owner text NOT NULL, chat text NOT NULL, case_id uuid NOT NULL, request_id text NOT NULL,
 offered_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(owner,chat,case_id),
 FOREIGN KEY(owner,chat,case_id) REFERENCES jobs(owner,chat,id)
);

-- ===== Telegram interaction state (additive; see README "Telegram interaction design") =====
-- Durable dedupe of inbound Telegram events. kind is 'message' (ext_id = message_id) or
-- 'callback' (ext_id = callback_query id). update_id is unique when given.
CREATE TABLE IF NOT EXISTS inbound_events(
 chat text NOT NULL, kind text NOT NULL, ext_id text NOT NULL, owner text NOT NULL,
 update_id bigint UNIQUE, status text NOT NULL DEFAULT 'received',
 received_at timestamptz NOT NULL DEFAULT now(), processed_at timestamptz,
 PRIMARY KEY(chat,kind,ext_id)
);
-- Every Telegram message the bot saw or sent, with explicit reply linkage. Transport state only:
-- the model never receives these ids. status: active | resolved | superseded | deleted | delete_failed.
CREATE TABLE IF NOT EXISTS tg_messages(
 owner text NOT NULL, chat text NOT NULL, message_id bigint NOT NULL,
 direction text NOT NULL CHECK (direction IN ('in','out')),
 kind text NOT NULL, reply_to bigint, ref_kind text, ref_id text,
 revision integer NOT NULL DEFAULT 1, status text NOT NULL DEFAULT 'active',
 batch_id uuid, created_at timestamptz NOT NULL DEFAULT now(), edited_at timestamptz,
 PRIMARY KEY(owner,chat,message_id)
);
CREATE INDEX IF NOT EXISTS tg_messages_ref ON tg_messages(owner,chat,ref_kind,ref_id);
-- Clarification questions proposed by the model and the server-issued, single-use option tokens.
CREATE TABLE IF NOT EXISTS questions(
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, request_id text NOT NULL,
 kind text NOT NULL, prompt text NOT NULL, allow_free_text boolean NOT NULL DEFAULT true,
 status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','awaiting_text','answered','answered_text','expired','superseded')),
 message_id bigint, card_text text, answer_option text,
 expires_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), answered_at timestamptz
);
CREATE INDEX IF NOT EXISTS questions_scope ON questions(owner,chat,status);
CREATE TABLE IF NOT EXISTS question_options(
 token text PRIMARY KEY, question_id uuid NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
 owner text NOT NULL, chat text NOT NULL, ordinal integer NOT NULL, kind text NOT NULL,
 label text NOT NULL, value text, case_id uuid,
 status text NOT NULL DEFAULT 'unused' CHECK (status IN ('unused','used','void')),
 used_at timestamptz, UNIQUE(question_id,ordinal),
 FOREIGN KEY(owner,chat,case_id) REFERENCES jobs(owner,chat,id)
);
-- Notification state of one reminder (one visible card per reminder). The business reminder row
-- (reminders.status/due/version) is unchanged by notification state; see README for the state machine.
-- revision is a fencing token: every claim/ack bumps it, and a worker may only record its result
-- if the revision it claimed is still current.
CREATE TABLE IF NOT EXISTS reminder_notices(
 reminder_id uuid PRIMARY KEY REFERENCES reminders(id) ON DELETE CASCADE,
 owner text NOT NULL, chat text NOT NULL,
 state text NOT NULL DEFAULT 'scheduled' CHECK (state IN ('scheduled','notified','snoozed','acknowledged','exhausted','failed','closed')),
 intent text, cycle integer NOT NULL DEFAULT 1, sent_count integer NOT NULL DEFAULT 0,
 attempts integer NOT NULL DEFAULT 0, next_at timestamptz, snoozed_until timestamptz,
 snooze_count integer NOT NULL DEFAULT 0, lease_until timestamptz, revision integer NOT NULL DEFAULT 1,
 message_id bigint, message_revision integer NOT NULL DEFAULT 0,
 acknowledged_at timestamptz, ack_action text, last_error text,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);

-- Standalone reminders have no associated job but are still retrievable evidence.
ALTER TABLE chunks ALTER COLUMN job_id DROP NOT NULL;
-- Raw turn archive is the source of truth. Search metadata/vectors are derived per turn.
CREATE TABLE IF NOT EXISTS conversation_vectors(
 owner text NOT NULL, chat text NOT NULL, message_id text NOT NULL, role text NOT NULL,
 content_hash text NOT NULL, content_norm text NOT NULL, embedding vector(768), embedding_model text,
 PRIMARY KEY(owner,chat,message_id,role),
 FOREIGN KEY(owner,chat,message_id,role) REFERENCES turns(owner,chat,message_id,role) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS conversation_vectors_scope ON conversation_vectors(owner,chat);
CREATE INDEX IF NOT EXISTS conversation_vectors_lex ON conversation_vectors USING gin(content_norm gin_trgm_ops);
CREATE INDEX IF NOT EXISTS turns_scope_time ON turns(owner,chat,created_at);

-- Tasks waiting for the user are independent of expiring question and approval cards.
CREATE TABLE IF NOT EXISTS task_intents (
 id uuid PRIMARY KEY, owner text NOT NULL, chat text NOT NULL, source_request text NOT NULL,
 source_quote text NOT NULL, task text NOT NULL, local_date date, local_time time, ambiguous_clock time, zone text NOT NULL,
 case_id uuid, case_query text, question text, version integer NOT NULL DEFAULT 1,
 state text NOT NULL CHECK (state IN ('open','proposed','cancelled')),
 approval_id uuid UNIQUE REFERENCES approvals(id), updated_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(owner,chat,case_id) REFERENCES jobs(owner,chat,id),
 CHECK ((state='proposed') = (approval_id IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS task_intents_scope ON task_intents(owner,chat,state,updated_at DESC);
-- Receipt and reply-to-task mapping, committed with the intents and their review cards.
CREATE TABLE IF NOT EXISTS task_turns (
 owner text NOT NULL, chat text NOT NULL, request_id text NOT NULL, intent_ids uuid[] NOT NULL,
 approval_ids uuid[] NOT NULL, response text NOT NULL, question jsonb,
 PRIMARY KEY(owner,chat,request_id)
);
ALTER TABLE questions ADD COLUMN IF NOT EXISTS task_intent_id uuid REFERENCES task_intents(id);
ALTER TABLE questions ADD COLUMN IF NOT EXISTS task_version integer;
ALTER TABLE tg_messages ADD COLUMN IF NOT EXISTS raw_text text;
ALTER TABLE tg_messages ADD COLUMN IF NOT EXISTS turn_request text;
CREATE INDEX IF NOT EXISTS tg_input_turn ON tg_messages(owner,chat,turn_request) WHERE turn_request IS NOT NULL;
