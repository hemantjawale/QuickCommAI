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
