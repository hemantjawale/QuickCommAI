"""Local Windows launcher. Run this file from the project root."""

import os
from pathlib import Path
import subprocess

import uvicorn


if __name__ == "__main__":
    # Use the bundled local server unless you supplied your own connection.
    if not os.getenv("MONGO_URI"):
        server = next(Path(".local").glob("mongodb-*/bin/mongod.exe"), None)
        if not server:
            raise SystemExit("Set MONGO_URI or install MongoDB as described in README.md.")
        Path(".local/data").mkdir(parents=True, exist_ok=True)
        # Keep MongoDB running between API restarts. Only accept local connections.
        import socket

        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", 27017)) != 0:
                subprocess.Popen(
                    [str(server), "--dbpath", ".local/data", "--bind_ip", "127.0.0.1",
                     "--logpath", ".local/mongo.log", "--logappend"],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
