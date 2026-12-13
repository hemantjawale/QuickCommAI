"""Run this from the project root to start the database and API."""

import uvicorn

from scripts.local_db import start_database

if __name__ == "__main__":
    start_database()
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
