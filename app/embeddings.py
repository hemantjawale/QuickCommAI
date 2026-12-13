"""Turn words into 384 numbers locally, using the same model for posts and agents."""

from functools import cache
import hashlib
import os
from threading import Lock
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HOSTED = os.getenv("QUICKCOMM_FREE") == "1"
inference_lock = Lock()


def conserve_memory(options):
    # Do not retain large temporary buffers between requests on Render Free.
    if HOSTED:
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False


def run_model(model, inputs):
    if HOSTED:
        with inference_lock:
            return model.run(None, inputs)
    return model.run(None, inputs)

MODEL = Path(__file__).resolve().parents[1] / ".local" / "model"
BASE = ("https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/"
        "resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/")
FILES = {
    "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def download_files(directory, base_url, files):
    # Download once. Check the exact file contents before loading the model.
    directory.mkdir(parents=True, exist_ok=True)
    for remote, digest in files.items():
        path = directory / Path(remote).name
        if not path.exists():
            urlretrieve(base_url + remote, path)
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                raise ValueError(f"Invalid download. Remove {path} and restart.")


@cache
def load_model():
    download_files(MODEL, BASE, FILES)
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    # The downloaded tokenizer adds blanks up to 128 tokens by default.
    # Don't let those blanks affect the average of a short sentence.
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=256)
    options = ort.SessionOptions()
    conserve_memory(options)
    session = ort.InferenceSession(str(MODEL / "model.onnx"), options, providers=["CPUExecutionProvider"])
    return tokenizer, session


def embed(text: str) -> list[float]:
    tokenizer, model = load_model()
    # The tokenizer splits the sentence into pieces that the model understands.
    tokens = tokenizer.encode(text)
    inputs = {
        "input_ids": np.array([tokens.ids], dtype=np.int64),
        "attention_mask": np.array([tokens.attention_mask], dtype=np.int64),
        "token_type_ids": np.array([tokens.type_ids], dtype=np.int64),
    }
    # We encode one sentence at a time, so there are no padding tokens to skip.
    # Average its token vectors to get one vector for the whole sentence.
    vectors = run_model(model, inputs)[0][0]
    sentence = vectors.mean(axis=0)
    return (sentence / np.linalg.norm(sentence)).tolist()
