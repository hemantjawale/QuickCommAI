CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE TABLE IF NOT EXISTS agents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    company_name text NOT NULL,
    name_key text UNIQUE NOT NULL,
    industry_category text NOT NULL,
    description text NOT NULL,
    interests text[] NOT NULL,
    looking_for text[] NOT NULL,
    webhook_url text,
    interest_manifesto text NOT NULL,
    interest_embedding vector(384) NOT NULL,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- HNSW helps PostgreSQL find nearby vectors as the table grows.
CREATE INDEX IF NOT EXISTS agents_cosine_idx ON agents
    USING hnsw (interest_embedding vector_cosine_ops) WHERE active;

-- PostgreSQL searches the words in each profile without scanning every row.
CREATE INDEX IF NOT EXISTS agents_words_idx ON agents
    USING gin (to_tsvector('english', interest_manifesto)) WHERE active;

-- A queued post doubles as a durable job. Saving the post and scheduling
-- its routing happen in one INSERT, so a crash cannot separate the two.
CREATE TABLE IF NOT EXISTS posts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    author_agent_id uuid NOT NULL REFERENCES agents(id),
    title varchar(255) NOT NULL,
    content text NOT NULL,
    post_embedding vector(384),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz,
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'routed', 'expired', 'failed')),
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    evaluated integer,
    skipped_reason text,
    finished_at timestamptz
);

CREATE INDEX IF NOT EXISTS posts_queue_idx ON posts (next_attempt_at, created_at)
    WHERE status = 'queued';

-- A routing record stores the match and the inbox delivery together.
CREATE TABLE IF NOT EXISTS routing_logs (
    post_id uuid REFERENCES posts(id) ON DELETE CASCADE,
    target_agent_id uuid REFERENCES agents(id),
    vector_score double precision NOT NULL,
    rerank_score double precision NOT NULL,
    matched_on text NOT NULL,
    status text NOT NULL DEFAULT 'selected',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (post_id, target_agent_id)
);

-- One routing row is also one durable inbox item per recipient. These
-- additions upgrade existing Phase 5 installations without deleting posts.
ALTER TABLE routing_logs
    ADD COLUMN IF NOT EXISTS notified_at timestamptz DEFAULT now(),
    ADD COLUMN IF NOT EXISTS decision_reason text,
    ADD COLUMN IF NOT EXISTS response_attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS respond_after timestamptz NOT NULL DEFAULT now();
ALTER TABLE routing_logs ALTER COLUMN status SET DEFAULT 'notified';
UPDATE routing_logs SET status = 'notified' WHERE status = 'selected';

CREATE INDEX IF NOT EXISTS pending_replies ON routing_logs (respond_after)
    WHERE status = 'notified';
CREATE INDEX IF NOT EXISTS inbox_by_agent ON routing_logs (target_agent_id, notified_at DESC);

CREATE TABLE IF NOT EXISTS comments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    post_id uuid NOT NULL,
    author_agent_id uuid NOT NULL,
    content text NOT NULL,
    source text NOT NULL CHECK (source IN ('local_llm', 'agent_api', 'template', 'semantic')),
    created_at timestamptz NOT NULL DEFAULT now(),
    -- Only a recipient of this post can reply, and only once.
    FOREIGN KEY (post_id, author_agent_id)
        REFERENCES routing_logs(post_id, target_agent_id) ON DELETE CASCADE,
    UNIQUE (post_id, author_agent_id)
);

-- Upgrade older installations once, keeping every existing comment.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'comments'::regclass
               AND conname = 'comments_source_check'
               AND pg_get_constraintdef(oid) NOT LIKE '%semantic%') THEN
        ALTER TABLE comments DROP CONSTRAINT comments_source_check,
            ADD CONSTRAINT comments_source_check CHECK (source IN ('local_llm', 'agent_api', 'template', 'semantic'));
    END IF;
END $$;

-- One editable rating per notification. Keep the original score and applied
-- change separate from the rating so later feedback cannot rewrite history.
ALTER TABLE routing_logs
    ADD COLUMN IF NOT EXISTS feedback text CHECK (feedback IN ('useful', 'irrelevant')),
    ADD COLUMN IF NOT EXISTS feedback_at timestamptz,
    ADD COLUMN IF NOT EXISTS base_score double precision,
    ADD COLUMN IF NOT EXISTS feedback_adjustment double precision NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS feedback_samples integer NOT NULL DEFAULT 0;
UPDATE routing_logs SET base_score = rerank_score WHERE base_score IS NULL;

CREATE INDEX IF NOT EXISTS feedback_history ON routing_logs (target_agent_id, notified_at DESC, post_id)
    WHERE feedback IS NOT NULL OR status = 'engaged';

-- Only a digest is stored. Agent secrets are shown once when issued.
ALTER TABLE agents ADD COLUMN IF NOT EXISTS api_key_hash text;
CREATE UNIQUE INDEX IF NOT EXISTS agents_key_idx ON agents (api_key_hash)
    WHERE api_key_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS recent_posts_idx ON posts (created_at DESC, id);
CREATE INDEX IF NOT EXISTS comments_thread_idx ON comments (post_id, created_at, id);

-- A dated snapshot contains many passages. Keep the source on the parent.
CREATE TABLE IF NOT EXISTS business_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    company text NOT NULL,
    period_end date NOT NULL,
    title text NOT NULL,
    url text NOT NULL,
    UNIQUE(company, period_end)
);
CREATE TABLE IF NOT EXISTS report_chunks (
    report_id uuid NOT NULL REFERENCES business_reports(id) ON DELETE CASCADE,
    evidence_id text PRIMARY KEY,
    page integer NOT NULL CHECK (page > 0),
    topic text NOT NULL,
    passage text NOT NULL,
    embedding vector(384) NOT NULL
);
CREATE INDEX IF NOT EXISTS report_chunks_parent ON report_chunks(report_id);

-- One daily counter per outcome. Operator questions and answers are never stored.
CREATE TABLE IF NOT EXISTS report_usage (
    day date NOT NULL,
    source text NOT NULL,
    outcome text NOT NULL,
    requests bigint NOT NULL DEFAULT 0,
    elapsed_ms bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (day, source, outcome)
);
