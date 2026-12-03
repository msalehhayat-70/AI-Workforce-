-- Migration 0001: initial schema (12 tables). Rules: sirf plain statements, har statement ';' par khatam,
-- string literals ke andar ';' nahi (app/db/sqlfile.py isay statement-by-statement chalata hai).

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL,
    password_hash text NOT NULL,
    name text NOT NULL,
    role text NOT NULL DEFAULT 'user',
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_users_role CHECK (role IN ('user', 'admin'))
);

CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email));

CREATE TABLE refresh_tokens (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_hash text NOT NULL UNIQUE,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);

CREATE TABLE tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title text NOT NULL,
    request text NOT NULL,
    status text NOT NULL DEFAULT 'queued',
    plan jsonb,
    result jsonb,
    budget_usd numeric(10, 4) NOT NULL DEFAULT 0.5,
    locked_until timestamptz,
    attempts integer NOT NULL DEFAULT 0,
    completed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_tasks_status CHECK (status IN ('queued', 'planning', 'waiting_input', 'running', 'waiting_approval', 'needs_review', 'completed', 'failed', 'cancelled')),
    CONSTRAINT ck_tasks_budget CHECK (budget_usd >= 0),
    CONSTRAINT ck_tasks_attempts CHECK (attempts >= 0)
);

CREATE INDEX ix_tasks_user_created ON tasks (user_id, created_at);

CREATE INDEX ix_tasks_status_locked ON tasks (status, locked_until);

CREATE INDEX ix_tasks_queue ON tasks (created_at) WHERE status = 'queued';

CREATE TABLE task_steps (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id uuid NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    step_key text NOT NULL,
    agent text NOT NULL,
    instruction text NOT NULL,
    depends_on jsonb NOT NULL DEFAULT '[]',
    status text NOT NULL DEFAULT 'pending',
    output jsonb,
    retry_count integer NOT NULL DEFAULT 0,
    error text,
    started_at timestamptz,
    finished_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_task_steps_task_key UNIQUE (task_id, step_key),
    CONSTRAINT ck_task_steps_agent CHECK (agent IN ('manager', 'research', 'data_analyst', 'content', 'seo', 'developer', 'qa')),
    CONSTRAINT ck_task_steps_status CHECK (status IN ('pending', 'running', 'completed', 'failed', 'skipped')),
    CONSTRAINT ck_task_steps_retry CHECK (retry_count >= 0)
);

CREATE TABLE events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    task_id uuid NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    step_id uuid REFERENCES task_steps (id) ON DELETE SET NULL,
    type text NOT NULL,
    message text NOT NULL,
    payload jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_events_task_id ON events (task_id, id);

CREATE TABLE llm_usage (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id uuid NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    step_id uuid REFERENCES task_steps (id) ON DELETE SET NULL,
    provider text NOT NULL,
    model text NOT NULL,
    input_tokens integer NOT NULL DEFAULT 0,
    output_tokens integer NOT NULL DEFAULT 0,
    cost_usd numeric(12, 6) NOT NULL DEFAULT 0,
    latency_ms integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_llm_usage_tokens CHECK (input_tokens >= 0 AND output_tokens >= 0),
    CONSTRAINT ck_llm_usage_cost CHECK (cost_usd >= 0)
);

CREATE INDEX ix_llm_usage_task ON llm_usage (task_id);

CREATE TABLE tool_calls (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    step_id uuid NOT NULL REFERENCES task_steps (id) ON DELETE CASCADE,
    tool_name text NOT NULL,
    input jsonb,
    output_summary text,
    status text NOT NULL,
    latency_ms integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_tool_calls_status CHECK (status IN ('ok', 'error'))
);

CREATE INDEX ix_tool_calls_step ON tool_calls (step_id);

CREATE TABLE qa_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    step_id uuid NOT NULL REFERENCES task_steps (id) ON DELETE CASCADE,
    verdict text NOT NULL,
    score integer NOT NULL,
    issues jsonb NOT NULL DEFAULT '[]',
    revision_no integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_qa_reviews_verdict CHECK (verdict IN ('pass', 'fail')),
    CONSTRAINT ck_qa_reviews_score CHECK (score BETWEEN 0 AND 100),
    CONSTRAINT ck_qa_reviews_revision CHECK (revision_no >= 0)
);

CREATE INDEX ix_qa_reviews_step ON qa_reviews (step_id);

CREATE TABLE approvals (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id uuid NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    action_type text NOT NULL,
    payload jsonb,
    status text NOT NULL DEFAULT 'pending',
    decided_by uuid REFERENCES users (id) ON DELETE SET NULL,
    decided_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_approvals_status CHECK (status IN ('pending', 'approved', 'rejected'))
);

CREATE INDEX ix_approvals_task ON approvals (task_id);

CREATE TABLE reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id uuid NOT NULL REFERENCES tasks (id) ON DELETE CASCADE,
    format text NOT NULL,
    path text NOT NULL,
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_reports_format CHECK (format IN ('pdf', 'docx')),
    CONSTRAINT ck_reports_version CHECK (version >= 1)
);

CREATE INDEX ix_reports_task ON reports (task_id);

CREATE TABLE files (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    task_id uuid REFERENCES tasks (id) ON DELETE CASCADE,
    filename text NOT NULL,
    mime text NOT NULL,
    size_bytes bigint NOT NULL,
    path text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_files_size CHECK (size_bytes >= 0)
);

CREATE INDEX ix_files_user ON files (user_id);

CREATE TABLE memories (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    kind text NOT NULL,
    content text NOT NULL,
    source_task_id uuid REFERENCES tasks (id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_memories_user ON memories (user_id);
