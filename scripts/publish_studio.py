"""Build the public report lab. Publish only when explicitly run with --push."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "frontend"
BRANCH = "codex/phase22-pages"
ADAPTER = "5ec4349d7bbb6e36dd812df885e1da369011a661cb97158f54d8e5cf86b7c078"


def verify_ranges(path):
    # Catch a stale or reordered download manifest before publishing it.
    manifest = json.loads((UI / "src/qwenChunks.json").read_bytes())
    with path.open("rb") as stream:
        actual = [sha256(part).hexdigest() for part in iter(lambda: stream.read(32 * 1024**2), b"")]
    if actual != manifest or path.stat().st_size != 1117320736:
        raise ValueError("Browser chunks do not match the local Qwen base")


def build(folder):
    verify_ranges(ROOT / ".local/llm/baseline-1.5b.gguf")
    adapter = ROOT / ".local/llm/phase19.gguf"
    if sha256(adapter.read_bytes()).hexdigest() != ADAPTER:
        raise ValueError("Run python -m scripts.setup_phase20 first")
    # Always use fresh output. No project secrets, local base or previous bundles.
    subprocess.run([shutil.which("npm"), "run", "studio", "--", "--outDir", str(folder)],
                   cwd=UI, check=True)
    shutil.copyfile(adapter, folder / "phase19.gguf")
    (folder / ".nojekyll").touch()
    for package, filename in [("@wllama/wllama", "LICENCE"), ("hash-wasm", "LICENSE"),
                              ("@fontsource-variable/manrope", "LICENSE"),
                              ("@fontsource-variable/inter", "LICENSE"), ("react", "LICENSE"),
                              ("react-dom", "LICENSE"), ("lucide-react", "LICENSE")]:
        source = UI / "node_modules" / package / filename
        shutil.copyfile(source, folder / (package.split("/")[-1] + "-license.txt"))


def publish(folder):
    # Keep the generated website off main. No forced updates or branch switches.
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=folder, text=True).strip()

    remote = subprocess.check_output(["git", "remote", "get-url", "origin"], cwd=ROOT, text=True).strip()
    git("init", "-q", "-b", BRANCH)
    git("remote", "add", "origin", remote)
    if git("ls-remote", "--heads", "origin", BRANCH):
        git("fetch", "-q", "--depth=1", "origin", BRANCH)
        git("reset", "--mixed", "FETCH_HEAD")
    git("add", "--all")
    if git("status", "--porcelain"):
        git("commit", "-m", "deploy: publish the verified Phase 19 browser report lab")
        git("push", "origin", BRANCH)
    print("Pages revision", git("rev-parse", "HEAD"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--push", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        build(folder)
        if args.push:
            publish(folder)
        else:
            print("Site built successfully. Use --push to publish.")
