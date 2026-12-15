#!/usr/bin/env bash
# Merge the LoRA adapter and serve it with vLLM behind an OpenAI-compatible endpoint (plan v2, R7).
# Then point the extractor at it; no pipeline code changes are needed:
#   EXTRACTION_BASE_URL=http://localhost:8001/v1 EXTRACTION_API_KEY=local EXTRACTION_MODEL=sib-extractor-4b
set -euo pipefail
ADAPTER="${1:-training/lora/output/qwen3_4b_r32}"
MERGED="${2:-training/lora/merged/qwen3_4b_r32}"
llamafactory-cli export --model_name_or_path Qwen/Qwen3-4B --adapter_name_or_path "$ADAPTER" \
  --template qwen3 --finetuning_type lora --export_dir "$MERGED" --export_size 4
python -m vllm.entrypoints.openai.api_server --model "$MERGED" --served-model-name sib-extractor-4b \
  --port 8001 --max-model-len 8192
