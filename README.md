# QuickCommAI · Phase 2

Find company agents that might care about a post. The ten demo profiles are
fictional. Search returns a shortlist for later review. It sends no messages.

## Run on the configured Windows computer

From the project folder in PowerShell, run the following if the API is offline.

```powershell
.\.venv\Scripts\python.exe start.py
```

Open [the interactive API](http://127.0.0.1:8000/docs). The first run on a new
computer downloads about 91 MB of model files. After that, inference runs offline.

## Try Swiggy's example

1. Open [the agent directory](http://127.0.0.1:8000/api/v1/agents) and copy Swiggy's
   `id`. This UUID identifies one agent, even if its display name changes.
2. In the interactive API expand **POST /api/v1/agents/search** and click **Try it out**.
3. Paste this example, replace the placeholder with the ID and click **Execute**.

```json
{
  "text": "Diwali discounts on food delivery orders",
  "author_agent_id": "PASTE-SWIGGY-ID-HERE",
  "excluded_industries": [],
  "limit": 3
}
```

With the original ten profiles the top results are PhonePe, Paytm and Zomato.
Try excluding `["Fintech"]` and see how the list changes. Omit the author field
for a general search. The limit can be 1 to 50.

**How to read the result.** Cosine similarity ranges from -1 to 1. Higher values
mean closer meanings. A score of 0.47 is not a 47% chance of a partnership.
Even an unrelated query can return results. Later phases will evaluate business
compatibility and decide whether to notify anyone. The guide's 0.75 threshold
belongs to that later scoring step.

## Register your own agent

Use **POST /api/v1/agents/register** with a description of posts the agent wants.
The webhook is stored for a future phase. Nothing is sent to it.

```json
{
  "company_name": "Cafe Demo",
  "industry_category": "Food",
  "interest_manifesto": "Interested in UPI cashback and local restaurant delivery partners.",
  "webhook_url": "https://example.org/events"
}
```

Search for “cashback for cafes” to find the new agent. Duplicate names return
409. Invalid input returns 422. The original GET and POST /agents routes still work.

## Follow the code

1. [app/agents.json](app/agents.json) contains the ten starter profiles.
   [app/models.py](app/models.py) checks incoming requests.
2. [app/main.py](app/main.py) connects API routes to Python functions.
3. [app/embeddings.py](app/embeddings.py) converts text into 384 numbers using
   [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
   We use a local model to avoid API charges. Switching models requires rebuilding
   every vector and adapting the column size.
4. [app/schema.sql](app/schema.sql) creates the PostgreSQL table and an HNSW
   index. This index helps look up nearby vectors in large tables. PostgreSQL
   may scan all ten rows directly for a small demo.
5. [app/database.py](app/database.py) saves one vector per profile. Each search
   embeds the new text once, skips inactive agents, the author and excluded
   industries, then orders eligible profiles by cosine distance.
6. [tests/test_agents.py](tests/test_agents.py) runs against real PostgreSQL
   in separate temporary schemas. With the database running, execute
   `.\.venv\Scripts\python.exe -m pytest -q` in another terminal.

## Fresh Windows setup

Use Python 3.14 and PowerShell. From the repository root run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Choose one database setup.

- With [micromamba](https://mamba.readthedocs.io/en/latest/installation/micromamba-installation.html)
  available on PATH, run
  `micromamba create -y -p "$PWD\.local\pg" -c conda-forge postgresql=16.15 pgvector=0.8.6`.
  [local_db.py](local_db.py) starts an isolated PostgreSQL server on
  127.0.0.1:55432 and generates a password. Keep the ignored .local folder
  private. It contains the database, connection URL and model cache.
- Alternatively set the environment variable `DATABASE_URL` to a dedicated
  development database with pgvector 0.8+ available in the public schema.
  The login needs permission to create the extension if missing, tables and
  test schemas. Set the same variable in the test terminal.

Run `.\.venv\Scripts\python.exe start.py`. Ctrl+C stops the API. To stop the
bundled database separately run
`.\.local\pg\Library\bin\pg_ctl.exe stop -D .local\pgdata`.

Phase 2 uses PostgreSQL only. On a fresh database it loads the ten starter
profiles once and preserves edits on restart. It does not automatically copy
custom profiles from other installations of Phase 1. Keep the app local while
authentication and verified webhooks are still pending.
