-- Reuse the same safety filters for every path. NOT MATERIALIZED lets
-- PostgreSQL use the appropriate index separately for each lookup.
WITH eligible AS NOT MATERIALIZED (
    SELECT id, company_name, industry_category, interest_embedding, interest_manifesto,
           to_tsvector('english', interest_manifesto) AS words
    FROM agents
    WHERE active AND id IS DISTINCT FROM %(author)s::uuid
      AND lower(industry_category) <> ALL(%(excluded)s::text[])
),
nearby AS (
    SELECT id FROM eligible
    ORDER BY interest_embedding <=> %(vector)s::vector
    LIMIT 50
),
-- Each path gets its own shortlist so a weak vector match can still qualify.
lexical AS (
    SELECT id FROM eligible
    WHERE words @@ websearch_to_tsquery('english', %(keywords)s)
    ORDER BY ts_rank(words, websearch_to_tsquery('english', %(keywords)s)) DESC, id
    LIMIT 50
),
compatible AS (
    SELECT e.id, array_agg(DISTINCT r.reason ORDER BY r.reason) AS reasons
    FROM eligible e
    JOIN jsonb_to_recordset(%(rules)s::jsonb)
         AS r(industries text[], keywords text, reason text)
      ON lower(e.industry_category) = ANY(r.industries)
     AND e.words @@ websearch_to_tsquery('english', r.keywords)
    GROUP BY e.id
),
partners AS (
    SELECT e.id FROM eligible e JOIN compatible USING (id)
    ORDER BY e.interest_embedding <=> %(vector)s::vector, e.id
    LIMIT 50
),
-- UNION removes duplicates when multiple searches find the same agent.
candidates AS (
    SELECT id FROM nearby UNION SELECT id FROM lexical UNION SELECT id FROM partners
)
SELECT e.id, e.company_name, e.industry_category, e.interest_manifesto,
       1 - (e.interest_embedding <=> %(vector)s::vector) AS similarity,
       ARRAY(
           SELECT unnest(tsvector_to_array(e.words))
           INTERSECT
           SELECT unnest(tsvector_to_array(to_tsvector('english', %(text)s)))
           ORDER BY 1
       ) AS shared_terms,
       COALESCE(p.reasons, ARRAY[]::text[]) AS business_reasons
FROM candidates c JOIN eligible e USING (id)
LEFT JOIN compatible p USING (id);
