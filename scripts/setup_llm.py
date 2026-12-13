"""Download and verify the Windows CPU runtime and local demo language model."""

import hashlib
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / ".local" / "llm"
RUNTIME = "https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-cpu-x64.zip"
MODEL = ("https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/"
         "9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf")


def fetch(url, filename, digest):
    path = ROOT / filename
    if not path.exists():
        print("Downloading", filename)
        urlretrieve(url, path)
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch. Remove {path} and run setup again.")
    return path


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    archive = fetch(RUNTIME, "runtime.zip", "5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef")
    fetch(MODEL, "qwen.gguf", "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db")
    with ZipFile(archive) as bundle:
        bundle.extractall(ROOT / "bin")
    print("The local reply model is ready.")
