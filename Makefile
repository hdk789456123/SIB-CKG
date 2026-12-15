# Research entry points (plan v2, R6). API targets may spend tokens when cache entries
# are missing. `reproduce` uses existing local outputs only; partial input returns 2.
PY ?= python
RUN ?= latest
SPLIT ?= dev
NIGHT_ARGS ?=
ASSETS_OUT ?=
NIGHT_OUT ?=
LORA_INPUT_SNAPSHOT ?=
LORA_OUT ?=
LORA_AUDIT_OUT ?= $(LORA_OUT).source_audit
LORA_MODEL ?=
LORA_PROMPT_VERSION ?=
NIGHT_REPLAY_ARGS = --lora-input-snapshot "$(LORA_INPUT_SNAPSHOT)" \
  $(if $(NIGHT_OUT),--run-dir "$(NIGHT_OUT)",) \
  $(if $(LORA_MODEL),--lora-model "$(LORA_MODEL)",) \
  $(if $(LORA_PROMPT_VERSION),--lora-prompt-version "$(LORA_PROMPT_VERSION)",)

# Modules written under plan v2 are lint-clean; older modules have known findings that are
# tracked separately, so CI lints this list rather than the whole tree.
LINT_PATHS = backend/infrastructure/ingestion/llm_extraction backend/infrastructure/ingestion/corpus \
  backend/infrastructure/eval/ai_review.py tests/infrastructure/eval/test_ai_review.py \
  tests/infrastructure/eval/test_graph_statistics.py \
  backend/infrastructure/eval/graph_query_binding.py tests/infrastructure/eval/test_graph_query_binding.py \
  backend/infrastructure/eval/regex_ablation.py scripts/build_regex_ablation.py tests/infrastructure/eval/test_regex_ablation.py \
  backend/infrastructure/ai/model_usage.py backend/infrastructure/eval/usage_io.py \
  backend/infrastructure/ai/chat_models.py backend/infrastructure/retrieval/hyde.py tests/infrastructure/ai/test_sdk_retry_control.py \
  scripts/summarize_model_usage.py tests/infrastructure/ai/test_model_usage.py \
  backend/infrastructure/eval/simple_baselines.py backend/infrastructure/eval/qa_response.py \
  scripts/run_simple_baselines.py tests/infrastructure/eval/test_simple_baselines.py \
  backend/infrastructure/diagnostics.py backend/infrastructure/eval/controlled_resources.py \
  backend/infrastructure/eval/historical_inputs.py backend/infrastructure/eval/historical_input_probe.py \
  backend/infrastructure/eval/historical_runtime.py backend/infrastructure/eval/historical_runtime_child.py \
  scripts/run_historical_qa.py tests/infrastructure/eval/test_historical_runtime.py \
  scripts/prepare_s2_inputs.py scripts/probe_s2_inputs.py tests/infrastructure/eval/test_historical_inputs.py \
  backend/infrastructure/eval/controlled_workflow.py scripts/run_controlled_qa.py tests/infrastructure/eval/test_controlled_workflow.py \
  backend/infrastructure/ingestion/retrieval_corpus.py scripts/build_retrieval_corpus.py \
  backend/infrastructure/ingestion/text_normalization.py backend/infrastructure/ingestion/numeric_evidence.py \
  scripts/audit_numeric_evidence.py backend/infrastructure/graph/formula.py \
  backend/infrastructure/graph/entity_resolution.py backend/infrastructure/graph/ontology.py \
  backend/infrastructure/graph/r4b_ontology.py scripts/audit_r4b_observation_replay.py scripts/audit_r4b_provenance_graph.py \
  backend/infrastructure/graph/kg_builder.py backend/infrastructure/graph/kg_store.py \
  backend/infrastructure/graph/source_measurements.py scripts/build_source_measurement_graph.py \
  backend/infrastructure/graph/material_merges.py scripts/material_merge_review.py \
  backend/infrastructure/tools backend/infrastructure/ml backend/infrastructure/eval/matching.py backend/infrastructure/eval/figures.py backend/infrastructure/eval/__init__.py \
  backend/infrastructure/eval/metrics.py backend/infrastructure/eval/extraction_io.py \
  backend/infrastructure/eval/qa_eval.py backend/infrastructure/eval/stats.py backend/infrastructure/eval/qa_runner.py backend/infrastructure/eval/bm25_system.py backend/infrastructure/eval/workflow_protocol.py backend/infrastructure/eval/historical_baseline.py backend/infrastructure/eval/historical_probe.py backend/config/v2_features.py scripts/run_qa_eval.py scripts/compare_qa_runs.py scripts/prepare_qa_workflows.py scripts/freeze_s2_baseline.py scripts/probe_s2_baseline.py scripts/eval_figures.py scripts/extract_figures.py \
  backend/infrastructure/retrieval/tokenization.py backend/infrastructure/retrieval/sparse.py backend/infrastructure/retrieval/bound_hybrid_index.py backend/infrastructure/retrieval/bound_index_store.py scripts/build_bound_hybrid_index.py scripts/materialize_bound_hybrid_index.py scripts/smoke_bound_hybrid_index.py scripts/finish_bound_index_pipeline.py backend/domain/query_intent.py scripts/build_sparse_index.py tests/integration/test_neo4j_live.py backend/workflows/research/nodes/graph_query.py \
  backend/workflows/research/nodes/rewrite.py scripts/build_kg.py scripts/eval_extraction.py \
  scripts/extract_llm.py scripts/screen_corpus.py scripts/build_corpus_registry.py \
  scripts/queue_mineru.py scripts/train_property_models.py scripts/prepare_ml_calibration.py scripts/run_ml_calibration.py scripts/run_knn_fit_cv.py scripts/prepare_lora_data.py scripts/audit_lora_data.py \
  scripts/select_gold_papers.py scripts/prepare_annotation_sheets.py scripts/export_regex_baseline.py \
  scripts/build_download_list.py scripts/kg_quality_sample.py scripts/analyze_kg.py \
  scripts/backfill_years.py scripts/run_full_extraction.py scripts/run_research_night.py scripts/audit_routing_footprint.py scripts/preview_routing_policy.py \
  scripts/export_thesis_assets.py backend/infrastructure/eval/ledger.py \
  backend/infrastructure/graph/v2_retrieval.py backend/infrastructure/retrieval/graph_retrieval.py \
  backend/infrastructure/graph/entity_resolution.py backend/infrastructure/graph/source_measurements.py \
  scripts/build_source_measurement_graph.py tests/infrastructure/graph/test_entity_resolution_ablation.py \
  tests/infrastructure/retrieval/test_graph_vector_fallback.py tests/integration/test_build_source_measurement_graph.py \
  backend/infrastructure/graph/entity_linking.py backend/infrastructure/retrieval/graph_entity_linking.py \
  backend/infrastructure/retrieval/figure_evidence.py backend/infrastructure/retrieval/figure_index.py \
  backend/infrastructure/retrieval/search.py backend/infrastructure/retrieval/runtime.py backend/config/settings.py \
  backend/infrastructure/retrieval/extract.py \
  backend/infrastructure/retrieval/citations.py scripts/build_figure_index.py tests/infrastructure/retrieval/test_figure_index.py \
  backend/domain/citation.py backend/workflows/research/contracts.py \
  backend/infrastructure/research/retrieval.py backend/infrastructure/research/answering.py \
  backend/infrastructure/research/verification.py scripts/finalize_research_night.py \
  scripts/prepare_figure_type_sample.py tests/infrastructure/research/test_graph_evidence_citations.py \
  backend/infrastructure/eval/coverage.py scripts/analyze_condition_coverage.py \
  scripts/audit_research_snapshot.py backend/workflows/research/nodes/answer_retry.py \
  backend/workflows/research/nodes/verify.py backend/workflows/research/nodes/finalize.py

.PHONY: help lint test corpus screen extract eval-regex eval-extraction kg train-models lora-data neo4j-up status night assets eval-qa qa-prepare reproduce backfill-years kg-quality kg-score analyze-kg

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

lint: ## ruff on plan-v2 modules
	$(PY) -m ruff check $(LINT_PATHS)

test: ## full test suite (no network, no Neo4j needed)
	@$(PY) -c 'import sys; print("TEST_PYTHON=" + sys.executable + " (" + sys.version.split()[0] + ")", flush=True)'
	$(PY) -m pytest -q

status: ## current-version extraction coverage, remaining papers and recorded cost (read-only)
	$(PY) scripts/run_full_extraction.py --status-json

night: ## finite resumable API extraction, graph, offline analysis and asset snapshot
	@test -n "$(LORA_INPUT_SNAPSHOT)" || { echo 'Set LORA_INPUT_SNAPSHOT to an explicit frozen replay JSONL.'; exit 2; }
	@test -f "$(LORA_INPUT_SNAPSHOT)" || { echo 'LORA_INPUT_SNAPSHOT must be an existing file.'; exit 2; }
	@$(PY) scripts/run_research_night.py $(NIGHT_REPLAY_ARGS) $(NIGHT_ARGS) || exit $$?; \
	  $(PY) scripts/export_thesis_assets.py $(if $(ASSETS_OUT),--out-dir "$(ASSETS_OUT)",)

assets: ## export existing result tables/cards/figures with source hashes (no API calls)
	$(PY) scripts/export_thesis_assets.py $(if $(ASSETS_OUT),--out-dir "$(ASSETS_OUT)",)

reproduce: ## offline graph/model/cache replay; partial coverage returns 2 and is labelled preview
	@test -n "$(LORA_INPUT_SNAPSHOT)" || { echo 'Set LORA_INPUT_SNAPSHOT to an explicit frozen replay JSONL.'; exit 2; }
	@test -f "$(LORA_INPUT_SNAPSHOT)" || { echo 'LORA_INPUT_SNAPSHOT must be an existing file.'; exit 2; }
	@$(PY) scripts/run_research_night.py --skip-extraction --unique-version $(NIGHT_REPLAY_ARGS) $(NIGHT_ARGS) || exit $$?; \
	  $(PY) scripts/export_thesis_assets.py $(if $(ASSETS_OUT),--out-dir "$(ASSETS_OUT)",)

eval-qa: ## explicit paid QA run: BENCHMARK=<approved jsonl> SYSTEM=direct|workflow [SPLIT=dev]
	@test -n "$(BENCHMARK)" || { echo 'Set BENCHMARK to an explicitly approved benchmark JSONL.'; exit 2; }
	@case "$(SYSTEM)" in direct|workflow) ;; *) echo 'Set SYSTEM=direct or SYSTEM=workflow.'; exit 2 ;; esac
	@case "$(SPLIT)" in dev|test) ;; *) echo 'Set SPLIT=dev or explicitly SPLIT=test.'; exit 2 ;; esac
	$(PY) scripts/run_qa_eval.py --benchmark "$(BENCHMARK)" --system "$(SYSTEM)" --split "$(SPLIT)"

qa-prepare: ## inspect local inputs and prepare isolated S3/S4 candidate settings; no model calls
	@test -f "$(QA_PROTOCOL)" || { echo 'Set QA_PROTOCOL to an explicit protocol JSON.'; exit 2; }
	@test -n "$(QA_PREP_OUT)" || { echo 'Set QA_PREP_OUT to a new output directory.'; exit 2; }
	$(PY) scripts/prepare_qa_workflows.py --protocol "$(QA_PROTOCOL)" --out-dir "$(QA_PREP_OUT)"

corpus: ## register PDFs (incremental, read-only)
	$(PY) scripts/build_corpus_registry.py

screen: ## rule + LLM screening of unscreened papers
	$(PY) scripts/screen_corpus.py

extract: ## gold extraction on SPLIT=dev by default; explicit test writes a new run
	@case "$(SPLIT)" in dev|test) ;; *) echo 'Set SPLIT=dev or explicitly SPLIT=test.'; exit 2 ;; esac
	@stamp=$$($(PY) -c 'from datetime import datetime; from zoneinfo import ZoneInfo; print(datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S-%f"))'); \
	  $(PY) scripts/extract_llm.py --gold-split "$(SPLIT)" --run-name "gold_$(SPLIT)_$$stamp"

eval-regex: ## baseline A on SPLIT=dev by default; unique split-labelled result directory
	@case "$(SPLIT)" in dev|test) ;; *) echo 'Set SPLIT=dev or explicitly SPLIT=test.'; exit 2 ;; esac
	@mkdir -p outputs/eval/regex_baseline
	@result_dir=$$(mktemp -d "outputs/eval/regex_baseline/$(SPLIT)_$$(TZ=Asia/Shanghai date +%Y%m%d-%H%M%S)_XXXXXX") || exit $$?; \
	  $(PY) scripts/export_regex_baseline_gold.py --split "$(SPLIT)" --out "$$result_dir/predictions.jsonl"; export_rc=$$?; \
	  if [ $$export_rc -ne 0 ]; then exit $$export_rc; fi; \
	  $(PY) scripts/eval_extraction.py --pred "$$result_dir/predictions.jsonl" --split "$(SPLIT)" --out-dir "$$result_dir"

eval-extraction: ## score RUN=outputs/runs/<id> on SPLIT=dev; unique output preserves old evaluations
	@case "$(SPLIT)" in dev|test) ;; *) echo 'Set SPLIT=dev or explicitly SPLIT=test.'; exit 2 ;; esac
	@test -f "$(RUN)/predictions_grounded.jsonl" || { echo 'Set RUN to an existing extraction run.'; exit 2; }
	@mkdir -p outputs/eval/extraction
	@result_dir=$$(mktemp -d "outputs/eval/extraction/$(SPLIT)_$$(TZ=Asia/Shanghai date +%Y%m%d-%H%M%S)_XXXXXX") || exit $$?; \
	  $(PY) scripts/eval_extraction.py --pred "$(RUN)/predictions_grounded.jsonl" --split "$(SPLIT)" --out-dir "$$result_dir"

kg: ## build the graph from a run: make kg RUN=outputs/runs/<id>
	$(PY) scripts/build_kg.py --run-dir $(RUN) --version v2.0

train-models: ## property models (needs enough grounded data)
	$(PY) scripts/train_property_models.py --run-dir $(RUN) --property specific_capacity

lora-data: ## SFT data from cached teacher outputs (no API calls)
	@test -n "$(LORA_INPUT_SNAPSHOT)" || { echo 'Set LORA_INPUT_SNAPSHOT to an explicit frozen replay JSONL.'; exit 2; }
	@test -n "$(LORA_OUT)" || { echo 'Set LORA_OUT to a new candidate output directory.'; exit 2; }
	@test -f "$(LORA_INPUT_SNAPSHOT)" || { echo 'LORA_INPUT_SNAPSHOT must be an existing file.'; exit 2; }
	@$(PY) -c 'import sys; from pathlib import Path; from scripts.run_research_night import export_lora_candidate; sys.exit(export_lora_candidate(*(Path(value) for value in sys.argv[1:4]), model=sys.argv[4] or None, prompt_version=sys.argv[5] or None))' "$(LORA_INPUT_SNAPSHOT)" "$(LORA_OUT)" "$(LORA_AUDIT_OUT)" "$(LORA_MODEL)" "$(LORA_PROMPT_VERSION)"

neo4j-up: ## start Neo4j (needs NEO4J_PASSWORD in .env)
	docker compose --profile kg up -d neo4j

backfill-years: ## fetch publication years from OpenAlex (cached, ~45 requests)
	$(PY) scripts/backfill_years.py

kg-quality: ## stratified triple audit sample (200 rows): make kg-quality VERSION=v2.0
	$(PY) scripts/kg_quality_sample.py --version $(VERSION)

kg-score: ## score an annotated sample: make kg-score VERSION=v2.0
	$(PY) scripts/kg_quality_sample.py --version $(VERSION) --score

analyze-kg: ## chapter-4 figures from the built graph: make analyze-kg VERSION=v2.0
	$(PY) scripts/analyze_kg.py --version $(VERSION)
