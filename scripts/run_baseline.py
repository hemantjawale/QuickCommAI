"""Run an unmodified GGUF locally on held-out conversations. No training or app server needed."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from hashlib import sha256, file_digest
import json
from pathlib import Path
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from scripts.setup_llm import ROOT, fetch

DATA = ROOT.parents[1] / "datasets" / "agent_sft"
MODEL_URL = ("https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/"
             "91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf")
DIGEST = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
PARAMS = {"temperature": 0, "seed": 15, "n_predict": 128, "cache_prompt": True,
          "stop": ["<|im_end|>", "<|im_start|>"]}


def cases(split):
    raw = (DATA / f"{split}.jsonl").read_bytes()
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    digest = sha256(raw).hexdigest()
    if split in manifest and digest != manifest[split]["sha256"]:
        raise ValueError("Dataset checksum mismatch")
    rows = [json.loads(line)["messages"] for line in raw.splitlines()]
    return digest, rows


def prompt(messages):
    # The reference assistant answer is never sent to llama.cpp.
    if [m["role"] for m in messages] != ["system", "user", "assistant"]:
        raise ValueError("Unexpected conversation format")
    return "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n"
                   for m in messages[:2]) + "<|im_start|>assistant\n"


@contextmanager
def server(model, slots, threads, log):
    # A loopback-only, short-lived server keeps the model in memory across cases.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    command = [str(ROOT / "bin/llama-server.exe"), "-m", str(model),
               "--host", "127.0.0.1", "--port", str(port), "--no-webui",
               "-np", str(slots), "-c", str(slots * 640), "-t", str(threads),
               "-tb", str(threads), "--cache-ram", "0", "--no-warmup"]
    with log.open("wb") as stream, subprocess.Popen(
        command, stdout=stream, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        try:
            for _ in range(240):
                if process.poll() is not None:
                    raise RuntimeError(f"Model server exited. See {log}")
                try:
                    with urlopen(url + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except URLError:
                    time.sleep(.5)
            else:
                raise TimeoutError("Model server did not start")
            yield url
        finally:
            process.terminate()
            process.wait(timeout=30)


def predict(url, index, messages, *, params=PARAMS, prefix=""):
    body = json.dumps(dict(params, prompt=prompt(messages) + prefix)).encode()
    request = Request(url + "/completion", data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=600) as response:
        result = json.load(response)
    if result.get("truncated"):
        raise ValueError(f"Context too short for row {index}")
    return {"index": index, "output": result["content"], "tokens": result["tokens_predicted"],
            "stop": result.get("stop_type")}


def evaluate(url, split, config, folder, slots):
    digest, rows = cases(split)
    meta = {"split": split, "dataset_sha256": digest, **config}
    metadata = folder / f"{split}.json"
    path = folder / f"{split}.jsonl"
    if metadata.exists():
        if json.loads(metadata.read_bytes()) != meta:
            raise ValueError("Incompatible checkpoint. Choose a different output directory.")
    elif path.exists():
        raise ValueError("Missing checkpoint metadata")
    else:
        metadata.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")
    done = set()
    if path.exists():
        # Only newline-terminated records are committed. A power loss may leave
        # one incomplete final record, which we rerun instead of trusting.
        data = path.read_bytes()
        if data and not data.endswith(b"\n"):
            with path.open("r+b") as stream:
                stream.truncate(data.rfind(b"\n") + 1)
        for line in path.read_bytes().splitlines():
            index = json.loads(line)["index"]
            if index in done or not 0 <= index < len(rows):
                raise ValueError("Unexpected checkpoint index")
            done.add(index)
    with path.open("ab") as out, ThreadPoolExecutor(slots) as pool:
        pending = [pool.submit(predict, url, i, row) for i, row in enumerate(rows) if i not in done]
        for future in as_completed(pending):
            item = future.result()
            out.write((json.dumps(item) + "\n").encode())
            out.flush()
            done.add(item["index"])
            if len(done) % 10 == 0 or len(done) == len(rows):
                print(split, len(done), "/", len(rows), time.strftime("%H:%M:%S"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Alternative GGUF for a matched comparison")
    parser.add_argument("--out", type=Path, default=ROOT.parent / "baseline")
    parser.add_argument("--slots", type=int, default=12)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--splits", nargs="+", choices=["challenge", "validation", "test"],
                        default=["challenge", "test"])
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    model = args.model or fetch(MODEL_URL, "baseline-1.5b.gguf", DIGEST)
    with model.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    exe = ROOT / "bin/llama-server.exe"
    config = {"model_sha256": digest, "server_sha256": sha256(exe.read_bytes()).hexdigest(),
              "format": "Qwen ChatML v1", "parameters": PARAMS, "slots": args.slots,
              "threads": args.threads, "context_per_slot": 640}
    with server(model, args.slots, args.threads, args.out / "server.log") as url:
        for split in args.splits:
            evaluate(url, split, config, args.out, args.slots)


if __name__ == "__main__":
    main()
