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

-- Selected means recommended, not notified. Delivery belongs to Phase 6.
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
