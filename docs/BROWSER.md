# Run QuickCommAI in the browser

[Open the public report lab](https://hemantjawale.github.io/QuickCommAI/)

1. Open the link in a recent desktop browser on a reliable connection. Allow several GB of free memory and about 1.2 GB of storage.
2. Choose a company and topic. The page immediately displays the reviewed summary and PDF link. These are available without downloading weights.
3. Select **Load model and run**. The first run downloads about 1.15 GB of weights. If you already have the exact base from Phase 20, expand **Already have the base file?** and choose `.local/llm/baseline-1.5b.gguf` instead. It is read on your device.
4. Read the decision and elapsed inference time. Change the topic and select **Run decision** again to reuse the loaded model. Closing the tab releases the worker.

## What runs where

GitHub Pages serves a static client, the compiled llama.cpp WebAssembly runtime and our [Phase 19](../models/quickcomm-qlora-phase19) adapter converted to GGUF. The browser fetches the [Qwen2.5-1.5B-Instruct Q4_K_M base](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) directly from Hugging Face. Inference runs on the visitor's CPU. There is no paid inference endpoint, server GPU, API key or background training job. Normal internet data charges and [GitHub Pages usage limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) can apply.

The client selects a passage from a snapshot of the 23 public [reviewed summaries](../app/reports.json). The model decides REPLY, CLARIFY or IGNORE for the selected topic. The displayed summary is source material. The model cannot rewrite the figures, change the citation, publish a comment or access the operator's database. To use free-form questions with pgvector and current indexed evidence, use the [operator Reports tool](REPORTS.md). The separate Render service keeps its extractive path in free mode.

## Inference and recovery

- The [worker client](../frontend/src/browserModel.ts) uses one CPU thread, a 768-token context, a single sequence and a six-token decision limit. It reuses the model across requests in the same tab. The timing shown excludes downloads and model initialization.
- Each of the 34 base file ranges has a [pinned SHA-256](../frontend/src/qwenChunks.json). Each range gets up to three attempts. The browser verifies cached parts before reuse. Cache eviction or private browsing can require downloading them again.
- If a transfer stops, select **Load model and run** again. If a network blocks HTTP range requests, choose the exact Q4_K_M base file using the file picker. A different quantization fails verification. The full local file and the adapter have their own pinned checksums.
- The local Python API separately keeps up to 64 hashes of successful exact replies. A changed date, question, model, passage or citation changes the cache key. It checks model files and database evidence even on repeat requests. Cache entries disappear on restart.

## Publish a revision

In a checkout with the [Phase 20 files](REPORTS.md#phase-20-local-inference) already prepared, install the frontend dependencies and run the checks from the repository root.

```powershell
npm --prefix frontend ci
npm --prefix frontend test
python -m scripts.publish_studio
```

The last command validates the range manifest against the local base and checks the converted adapter before building into a temporary directory. To publish, run `python -m scripts.publish_studio --push`. The script makes a fast-forward update to `codex/phase22-pages` on origin. GitHub Pages serves that branch from its root. Only the compiled site, licenses and converted adapter are published. Refresh the site after changes to the reviewed data. Updating the main branch alone does not refresh the snapshot.

The report lab uses [wllama](https://github.com/ngxson/wllama) and [hash-wasm](https://github.com/Daninet/hash-wasm). The build includes the runtime and dependency license files.
