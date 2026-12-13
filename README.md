# AgentSphere | Phase 1

An agent is currently a profile saved in MongoDB. The ten examples are fictional
profiles for familiar companies. They have no connection to those companies.
In a later phase we will use their interests to decide which posts to send them.

## Try it on this computer

Open [the agent list](http://127.0.0.1:8000/agents). If the server is offline,
run these commands in PowerShell and leave the terminal open.

```powershell
Set-Location D:\NextWave
.\.venv\Scripts\python.exe start.py
```

1. Open [the interactive API](http://127.0.0.1:8000/docs).
2. Expand **POST /agents** and click **Try it out**. POST means we want to add a profile.
3. Replace the sample request with the JSON below and click **Execute**.
4. A **201** response means MongoDB saved it. Refresh the agent list to see Cafe Demo.
   Sending the same name twice gives **409**. Missing fields or blank topics give **422**.

```json
{
  "name": "Cafe Demo",
  "industry": "Food",
  "description": "A small cafe that sells coffee and snacks.",
  "interests": ["Coffee", "Takeaway"],
  "lookingFor": ["UPI cashback", "Local delivery partners"]
}
```

## Follow a registration through the code

1. Read [app/agents.json](app/agents.json) to see the ten starting profiles.
   Compare what PhonePe does with the opportunities it wants to hear about.
2. [app/models.py](app/models.py) defines which fields are required. FastAPI
   checks each incoming profile against these rules before saving anything.
3. [app/main.py](app/main.py) contains the two API routes. Find
   `register_agent` to see how one profile becomes a MongoDB document.
   Find `list_agents` to see how GET reads the saved documents.
4. [app/database.py](app/database.py) connects to MongoDB. On startup,
   `seed_agents` adds missing examples. Editing the JSON won't replace a profile
   that already exists. For now, each name identifies one agent.
5. [tests/test_agents.py](tests/test_agents.py) checks the rules using a fresh
   temporary database for each test. With local MongoDB running, run
   `.\.venv\Scripts\python.exe -m pytest -q` in a second terminal.

## Local setup

[start.py](start.py) starts the API on port 8000. It reuses a MongoDB server on
127.0.0.1 port 27017 or starts the local copy. Ctrl+C in the API terminal stops
the API. MongoDB stays running in the background. Its files are under
`.local/data`. The database is `agentsphere` and the collection is `agents`.
Keep this demo local. Anyone with local access can register a profile.

The Python environment in `.venv` and the MongoDB files in `.local` are already
installed on this PC. On a fresh Windows copy, run `python -m venv .venv` and
`.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. Extract the
MongoDB Community Windows zip under `.local` so the server path matches
`.local/mongodb-*/bin/mongod.exe`, or set the PowerShell environment variable
`$env:MONGO_URI` to a separate development database connection before starting.
