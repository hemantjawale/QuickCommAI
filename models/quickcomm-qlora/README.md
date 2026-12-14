# QuickCommAI · QLoRA adapter

This directory contains a PEFT adapter for [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/tree/989aa7980e4cf806f80c7fef2b1adb7bc71aa306). The base weights are required separately. The existing 0.5B demo model cannot load this adapter.

The [trainer](../../scripts/train_qlora.py) used 2,420 synthetic conversations, NF4 double quantization, FP16 compute, rank 8, alpha 16 and dropout 0.05 on a Tesla T4. The adapter updates seven projections per layer across 28 layers. Only the 9,232,384 adapter parameters were trainable. The training objective includes assistant tokens and excludes prompts and padding.

## Development results

Both runs used the same 60 synthetic validation prompts, greedy decoding, a 128-token limit and the [explicit output instructions](../../scripts/qlora_data.py). The control used the same 4-bit base with adapters disabled. Phase 16 used different prompts, quantization and examples, so its figures are not the control for this comparison.

| Metric | Base | Reloaded adapter |
| --- | ---: | ---: |
| Correct decision, allowing a Markdown fence | 20/60 | 46/60 |
| Strict JSON contract | 0/60 | 60/60 |
| Macro F1 | 0.178 | 0.741 |
| Exact citation on required cases | 1/8 | 8/8 |

Validation loss across all 440 development examples went from 1.1778 to 0.0600 after epoch one and 0.0443 after epoch two. Epoch two was selected after 304 optimizer steps. These numbers describe **validation**. The same split was used for checkpoint selection. The separate [Phase 18 evaluation](../../benchmarks/llm/phase18) found 84.3% test accuracy and 60.0% challenge accuracy.

Of 14 incorrect actions, eight requests received clarification instead of a reply, one clarification case received a reply, and five messages that should have been ignored received follow-up questions. Those five claimed approval for free offers (validation indices 142, 196, 205, 370 and 415). No benefit was explicitly promised. The sample is small and formulaic. Keep automatic publication disabled given the missed requests and stale figure in Phase 18.

[Run settings and metrics](../../benchmarks/llm/phase17/run.json) · [Before](../../benchmarks/llm/phase17/before.json) · [After](../../benchmarks/llm/phase17/after.json) · [Training notebook](../../notebooks/QuickCommAI_QLoRA.ipynb)

## Load for offline evaluation

From the repository root in a CUDA environment with the training dependencies, use the pinned base revision and the matching tokenizer.

```python
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from scripts.train_qlora import BASE, REVISION
from scripts.qlora_data import examples

tokenizer = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                           bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.float16)
base = AutoModelForCausalLM.from_pretrained(BASE, revision=REVISION, device_map={"": 0},
                                           quantization_config=quant, dtype=torch.float16)
model = PeftModel.from_pretrained(base, "models/quickcomm-qlora").eval()
# Send only the system and user turns.
prompt = tokenizer.apply_chat_template(examples("validation")[0][:2],
                                       tokenize=False, add_generation_prompt=True)
inputs = tokenizer(prompt, add_special_tokens=False, return_tensors="pt").to("cuda")
with torch.inference_mode():
    result = model.generate(**inputs, max_new_tokens=128, do_sample=False)
print(tokenizer.decode(result[0, inputs.input_ids.shape[1]:], skip_special_tokens=True))
```

Run `python -m pytest tests/test_qlora.py -q` for offline integrity and score checks without a GPU. Use `python -m scripts.verify_qlora path/to/QuickCommAI-Phase17.zip` for a fresh notebook export.
