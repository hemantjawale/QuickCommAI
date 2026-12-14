# QuickCommAI Phase 19 adapter

This offline PEFT adapter requires [Qwen2.5-1.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/tree/989aa7980e4cf806f80c7fef2b1adb7bc71aa306). Use the [loading example](../quickcomm-qlora/README.md#load-for-offline-evaluation) with the adapter directory set to `models/quickcomm-qlora-phase19`. The live demo does not load these weights.

The [training run](../../benchmarks/llm/phase19/run.json) used a Tesla T4, rank 8, alpha 16, NF4 double quantization and 9,232,384 trainable parameters. The trainer selected epoch one at step 204 because validation loss increased from 0.04442 to 0.04823 in epoch two. The [dataset](../../datasets/agent_sft/phase19) included 3,256 synthetic training conversations and 649 validation conversations.

Use for offline decision experiments. The [paired evaluation](../../benchmarks/llm/phase19) found missed requests, unnecessary replies to ambiguous messages and incomplete report coverage. Keep human review for business commitments and independently verify report claims.

Adapter SHA-256 is `41cbefca8133347f37763d56f8493cc2de2d2959c2c21dd1ecdbe9a6f836369c`.
