# Data card: sodium-ion cathode performance database

Current snapshot checked on 2026-12-18 (AI-R6-001). Sources are the frozen files below;
the dated 2026-12-13/14 engineering entries describe their historical state, not current gates.

- Corpus: **2,253 primary papers**, 2,268 registry entries including 15 duplicate copies;
  source: `data/processed/corpus_summary.json`. The 1,934 research-paper extraction pool
  and 2,136-paper retrieval snapshot are different denominators.
- Gold: **30 papers (dev 5 / test 25), 616 measurements (dev 116 / test 500)**,
  frozen at `data/gold/versions/r0-final-20261215-v1/`. The 107 scientific ambiguity IDs
  represent 92 retained rows and 15 already excluded records: report **616 / 524**
  sensitivity scopes together. This AI-assisted freeze is not scientific certification.
- R5: **124 verified questions (dev 29 / test 95)** in `data/benchmark/v2/`.
  Formal batch 2 retained all 646 executions across 14 groups; main quality denominators
  are 92 / 75 after excluding 3 mechanism cases from test 95 / 78 scopes. Mechanism is
  qualitative only. Source: `outputs/eval/r5/batch2-20261216/summary.json` and tables.
- Structured graph: **v2.4-material-hygiene, 51,091 nodes / 106,626 edges /
  34,942 measurements**, from its `nodes.jsonl`, `edges.jsonl` and `manifest.json`.
  S3/S4 bind v2.4; frozen S2 still binds v2.2, a system/graph-version confound
  disclosed in OQ-R5-012. Graph provenance is not measurement correctness.
- R4 component dev diagnostic: fixed C1, **5 rounds**, ok counts **15,13,13,14,14 / 29**;
  correct counts **6,10,6,7,7 / 26** (3 mechanism questions excluded).
  Report count mean ± sample SD: **13.8 ± 0.8366600265** and **7.2 ± 1.6431676725**;
  ranges 13–15 and 6–10. Source: `outputs/eval/r4/repeat-20261218/repeat_summary.json`.
  These are n=5 descriptive statistics on development questions, without causal or
  generalization claims; no best-round selection. OQ-R4-002 remains open.
- Review disclosure: triple precision **148/200**, Wilson 95% **[0.6751, 0.7959]**
  (`outputs/kg_quality/v2.0/score.json`, AI-R5-005); figure type agreement **88/100**
  (`outputs/eval/r2b/figure_type_ai_review.json`, AI-R2B-001). Both are AI-assisted
  reviews, not human annotations; quality certification remains false.
- Full text index: complete **256,944 chunks**, Chroma + sparse arrays + SQLite at
  `outputs/indices/20261214-registry-bge-m3-v1/index/manifest.json`; completion alone
  does not establish retrieval quality or a change to the default application settings.

- **Graph-query row binding (2026-12-14)**: controlled returned rows are compared with
  the bound graph's actual measurement/material/evidence/publication chain, scalar fields,
  six conditions, source row and quote. Missing fields, changed values, status upgrades and
  conflicting extra quote aliases fail. The fixed projection was replayed over all 34,942
  source measurements and 8,551 regex candidates without changing either graph. Source
  sample labels/formulae and unreviewed states reach query documents and citations; the UI
  marks explicit regex candidates and unreviewed claims. This verifies graph-row fidelity,
  not original claim semantics, query completeness or actual Neo4j execution. See
  `docs/thesis_planning/2026-12-14-graph-query-row-binding-contract.md`.

- **Regex structured-data ablation (2026-12-14)**: 8,551 unverified measurement candidates
  (1,013 capacity; 7,538 retention) are derived independently from 218,461 original research
  chunks of the common 256,944-chunk snapshot. The original regex extractor/converter and
  deduplication key are retained; 9,963 origin witnesses remain traceable. The separate
  graph has 40,553 nodes and 79,637 edges; all 1,934 publication titles/DOIs/years match
  the common bibliography. No LLM measurements or material claims are imported.
  Grounding status stays blank, claim support remains unassessed and training eligibility
  is false. Chunk maxima, first-formula attribution and condition pairing are weak baseline
  assumptions, not reviewed scientific facts. This input grouping differs from the older
  1,200-character Markdown baseline; old scores/counts do not carry over. See
  `docs/thesis_planning/2026-12-14-regex-data-ablation-contract.md`.

- **Controlled nested model usage (2026-12-14)**: S0/S1, frozen-v0.5 S2 and v2 S3/S4
  persist per-call starts and terminal records, including planning, generation, judging,
  reflection, HyDE, rewriting and Text2Cypher retries. Missing response usage keeps the
  aggregate total unknown; failed calls remain in the inventory. End-of-run checks compare
  durable records with execution records. Synthetic native-workflow probes account for all
  four S2 calls and all six calls across two v2 questions. No real model invocation,
  scientific QA, human review or GPU training occurred; internal SDK HTTP retries and
  monetary charges remain unverified. See
  `docs/thesis_planning/2026-12-14-model-usage-ledger-contract.md`.

- **Controlled S0/S1 candidates (2026-12-14)**: original-plan qwen-plus direct answering
  and the common-primary direct control have distinct names. S1 uses that same bound
  common generator and the complete 2,136-paper/256,944-chunk BM25 snapshot. Default checks
  make no model calls; execution needs a source-bound human-review declaration and
  explicit run flag. Per-question atomic traces, input/code drift guards, shared scorer,
  failed-item retention and final full SHA verification are connected. Three actual BM25
  queries used explicitly synthetic generation only. No scientific QA, online model
  availability, final protocol freeze, human approval or GPU training is claimed. See
  `docs/thesis_planning/2026-12-14-s0-s1-controlled-baseline-contract.md`.

- **Full entity-linking ablation inputs (2026-12-14)**: the separate final graph has one
  independent material per accepted source measurement: 34,942 material and 34,942 measurement
  nodes, 79,737 total nodes and 112,745 edges. Original measurement IDs, raw source JSON,
  six conditions, values/units, measurement-specific quotes and publication links are retained;
  the source-row inventory is byte-identical. No repeated-label/formula merge or material-sidecar
  enrichment is applied. The no_entity_linking recipe also disables query alias/normalized
  formula/vector matching; the earlier no_vector_entity_fallback remains a narrower variant.
  Early 8,179-material candidates are superseded and cannot support the full ablation.
  The real resource gate rejects a still-merged graph before model construction. Scientific
  QA/precision/recall and actual Neo4j are not certified; 510 protected files remain unchanged.
  See `docs/thesis_planning/2026-12-14-full-entity-linking-ablation-contract.md`.

- **Controlled original S2 execution engineering (2026-12-14)**: the frozen original
  nine-node workflow now reaches shared dense storage, CPU reranker scores, explicit model
  transport and the common scorer through declared process adapters. Original BM25/RRF,
  GraphRAG and verification remain in the old worker; source files are unchanged. A clearly
  synthetic provider integration traverses the full native flow with 70 source-bound modules,
  and actual end-resource validation still rejects the missing real index. Real default CLI
  checks stop before workers/models/network with no scored output. Fixture identities are
  distinct from formal S2 identities, and dependency versions are recorded. No gold, human
  signoff, corpus row or scientific QA result changed; 512 protected files remain unchanged.
  Actual dense/Hybrid/model validation and formal QA/cost accounting remain pending. See
  `docs/thesis_planning/2026-12-14-s2-controlled-runtime-contract.md`.

- **Historical input compatibility (2026-12-14)**: a separate byte-identical text copy
  retains 2,136 papers/256,944 chunks. The same source-row graph supplies 34,942 original
  measurements from 1,872 papers with accepted measurements; these are distinct denominators.
  Original sample labels, values, units, six condition fields and full quotes are preserved.
  The unmodified v0.5 BM25/graph builder/Louvain/GraphRAG read the complete inputs locally;
  18 backend module origins match frozen Git bytes. Independent original-file/row checks
  cover 34,942 rows/733,782 fields, plus exact top-eight BM25 ranks for three full-corpus queries.
  No scientific QA/relevance result is claimed. The old builder lacks fields for 750 energy
  density and 1,489 diffusion coefficient records and does not read structured conditions;
  those inputs remain present. Its native property keys collapse 25 extra rows in 24 groups,
  documented without approving scientific deduplication. No gold/review/production data
  changed, and 505 protected files remain unchanged. Dense/Hybrid and full original QA remain
  pending. See `docs/thesis_planning/2026-12-14-s2-input-compatibility-contract.md`.

- **Controlled S3/S4 runtime engineering (2026-12-14)**: fixed recipes now use the native
  workflow, shared scorer, strict resource/topology checks and explicit answer-used citations.
  Per-question traces are written atomically; trace persistence failure prevents further model
  calls and invalidates run completion. Real check-only S3/S4 both stop at the missing complete
  bound index, with no model construction, network, database connection or scored output.
  The full 51,110-node/106,666-edge source graph matches captured native importer rows; this
  does not execute Cypher or verify a real Neo4j instance. All 480 protected files remain
  unchanged. No corpus labels, human signoffs or benchmark status changed, and no scientific
  QA/quality result is claimed. Nested workflow usage/cost accounting is still incomplete.
  See `docs/thesis_planning/2026-12-14-r5-controlled-runtime-contract.md`.

- **Historical S2 source identity (2026-12-14)**: the repository's public v0.5 code
  commit 49c7089 and complete Git tree are frozen independently (335 original files).
  Original workflow software tests pass with fixture dependencies; private historical
  model/corpus/index settings are not recovered. The old 80-question material retains
  its historical status and is not promoted into the approved v2 benchmark. No corpus,
  gold annotation, model run or human approval changed. See
  `docs/thesis_planning/2026-12-14-s2-historical-source-contract.md`.

- **Bound dense/sparse indexing (2026-12-14, in progress)**: the existing 256,944 source
  chunks are being encoded on CPU with local BGE-M3 weights, into atomic resumable
  dense/sparse shards. Every chunk fits the 1,024-token limit (full-corpus max 698).
  A captured 3,072-row prefix and all 6,410 source inputs were independently checked;
  143 protected files remained unchanged. Chroma/CSR/catalog and retrieval wiring pass
  software fixtures; the full index and real-corpus functional smoke remain pending.
  No QA/relevance result, human approval, GPU training or production switch is implied.
  See `docs/thesis_planning/2026-12-14-bound-index-progress.md`.

- **Workflow experiment preparation (2026-12-14)**: nine isolated S3/S4/ablation candidate
  settings bind the registry retrieval snapshot, source-row graph, aliases and local model
  content hashes. The preparation CLI rechecked 6,410 corpus inputs; 141 protected files
  remained unchanged. The selected dense store and sparse index are missing; the optional
  99-figure index remains unverified in this preparation. No model/API/GPU run or scientific
  evaluation took place. Human review and GPU training remain unauthorized. Preparation
  is not a runnable/certified experiment. See
  `docs/thesis_planning/2026-12-14-r5-workflow-protocol-contract.md`.

- **Source**: publisher PDFs collected by the author through institutional access. PDFs and
  full texts are **not** redistributed; only extracted facts, DOIs and short evidence quotes.
- **Source completeness audit**: a read-only page-index check of the frozen 1,934-paper
  extraction set covered 23,746 PDF pages. Registry page counts and source hashes matched;
  one unindexed P1807 page was visually a publisher watermark page. P2182 remains a known
  incomplete two-page source copy of an article whose header states 1–11 pages, so a
  complete-source re-extraction is pending. Page-index coverage does not certify OCR text
  completeness or scientific correctness. Full evidence: `docs/thesis_planning/2026-12-13-r1-corpus-page-coverage.md`.
- **Size** (frozen 2026-12): 2268 registry entries / 2253 primary papers (15 duplicate
  copies kept for provenance). The truncated source PDF P0121 was excluded with a registry backup.
- **Selection**: de-duplicated by content hash / DOI / title; screened as research article
  (1934), review (115), computational (87), off-topic (117) — rules + LLM.
  Manual screening spot-check labels remain unfilled, so screening accuracy is not yet known.
  Cathode families: layered oxide 1839, polyanion 224, Prussian blue analogue 63,
  other 13, unknown 114.
- **Parsing**: MinerU cloud, `vlm` pipeline; all 2253 primary papers have nonempty parsed
  text. The measurement database uses only the 1934 original cathode research papers;
  reviews and computational papers remain available to the broader RAG corpus.
  Nonempty parsing does not certify source completeness. The 2026-12-13 priority audit
  found P2182 contains a ResearchGate cover and only the first article page, despite an
  article header indicating pages 1–11. Its existing source/parse remains preserved;
  full-article re-extraction is blocked pending a complete source revision. See
  `docs/thesis_planning/2026-12-13-r1-priority-source-coverage.md`.
- **Records**: one measurement = property, value, unit and the conditions it was measured
  under (current density / C-rate, voltage window, cycle, temperature), with the verbatim
  evidence quote and a grounding status.
- **Known limits**: values only from text, tables and captions (figure-only values are out of
  scope in v1); abbreviations unresolved by the paper stay paper-scoped; extraction F1 and graph
  precision are reported with confidence intervals in the thesis, not asserted here.
- **Gold standard**: `data/gold/versions/r0-final-20261215-v1/` (30 papers,
  616 measurements; dev 116 / test 500; paper split dev 5 / test 25). Frozen with
  disclosed scientific ambiguities, using AI-assisted review (AI-R0-008/009).
  Historical 572-row results and reconciled F1=1.000 are not scores on this freeze;
  neither establishes condition agreement or original blind IAA. Use both 616/524 scopes.
- **Processing version**: `r2_integrity_v1` records batch failures explicitly, checks the
  value in the source block, and preserves small-magnitude values during deduplication.
  Grounding does not establish that a value belongs to the correct material and conditions;
  the existing AI-assisted 200-triple review does not substitute for independent human certification. Historical outputs remain preserved.

- **Numeric-grounding diagnostic (2026-12-13)**: four frozen rows were linked to
  exact source hashes and three PDF pages. Visible numbers include two range endpoints;
  one quote also differs from the PDF's cycle wording. A generic parser prototype was
  rejected after counterexamples involving joined numbers, sample labels and unit case.
  No production parser or historical status was changed. See
  `docs/thesis_planning/2026-12-13-r2-numeric-grounding-review.md`.

- **Unit-bearing numeric candidate audit (2026-12-13)**: a new offline parser keeps raw
  spans, explicit SI units, Decimal values and scalar/range roles. It does not replace
  production grounding. A 37,637-row diagnostic queue contains 155 newly located exact
  numeric/unit matches and 742 legacy-pass rows with endpoint matches (740 without a
  separate same-value scalar in the quote). These are review signals, not error labels;
  source/material/condition semantics remain unverified. See
  `docs/thesis_planning/2026-12-13-r2-numeric-evidence-contract.md`.

- **Downstream numeric-role exposure (2026-12-13)**: 253 measurement targets in 107
  candidate examples contain a matched endpoint expression, including ranges and
  condition-dependent changes. 245 have an exact normalized quote anchor; eight remain
  nonexact. These are review signals, not error labels. Current grounded modelling
  tables contain 297 capacity and 95 retention rows linked to the endpoint review queue.
  No data, graph, model or training status was changed. See
  `docs/thesis_planning/2026-12-13-r2-downstream-numeric-exposure.md`.

- **R7 source-context review package (2026-12-13)**: 107 examples and 253 target
  items now have a local review package with raw inputs/targets, 366 PDF page previews
  and an empty human-review CSV. Eight nonexact quotes remain explicitly nonexact;
  content-list page markers, adjacent pages and numeral-search suggestions are distinct.
  This is review preparation, not scientific validation or training approval. See
  `docs/thesis_planning/2026-12-13-r7-source-context-review-pack.md`.

- **Source-row graph candidate (2026-12-13)**: an isolated v2.2 graph preserves one
  Measurement node per accepted frozen source row (34,942), including sample label,
  conditions, original record JSON and the measurement's exact quote edge. Shared
  composition nodes no longer force separate source measurements to merge. This graph
  was verified offline and is not the production default; source fidelity does not certify
  material/condition semantics or extraction correctness. See
  `docs/thesis_planning/2026-12-13-r3-source-measurement-contract.md`.

- **Source-row query fidelity (2026-12-13)**: the opt-in JSONL consumer preserves all
  34,942 accepted source measurements, including their exact sample names, original
  formulas, source row/hash bindings and measurement-specific quotations. Shared graph
  composition and original sample formula are separate fields. Exact sample queries
  respect paper scope and avoid global-alias/variant expansion. Citation lists still
  deduplicate source locations; complete measurement provenance is retained in evidence
  documents. 1,257,930 source-to-consumer checks passed. This verifies provenance
  transmission, not extraction accuracy or scientific correctness; the graph remains
  a candidate and claim support remains unassessed. See
  `docs/thesis_planning/2026-12-13-r4-source-query-fidelity.md`.

- **Verifier provenance (2026-12-13)**: complete quotations, sample/measurement
  identities, source-row/hash bindings and unassessed claim status are retained in
  judge/reflection inputs for the source-row graph. All 34,942 documents were checked;
  one P1689 quotation (829 characters) was incomplete in the old 600-character snippet.
  This is input preservation, not a measured improvement in factual accuracy. No real
  judge or reflection model was invoked. See
  `docs/thesis_planning/2026-12-13-r4-verifier-source-fidelity.md`.

- **R0 condition-review preparation (2026-12-13)**: 51 existing annotation pairs
  (70 condition disagreements) now have exact CSV row/hash bindings, both original
  quotations/notes and 83 source PDF page previews. Ten pairs also differ in raw sample
  labels. Nine of the 60 unreviewed R5 numeric-record candidates share these gold rows.
  No annotation, candidate reference or human decision was changed; this is not a new
  blind-agreement result. See `docs/thesis_planning/2026-12-13-r0-condition-review-pack.md`.

- **R5 numeric-candidate review preparation (2026-12-13)**: 60 unreviewed
  candidates from 21 papers now have exact gold-row bindings, source quotations and
  92 PDF page previews. Nine share unresolved R0 records; two P0162 quotations include
  an annotation-sheet marker, preserved and flagged with a source-location suggestion.
  No reference answer, verified flag or test result was changed. See
  `docs/thesis_planning/2026-12-13-r5-source-review-pack.md`.

- **Template query numeric fidelity (2026-12-14)**: parameterized fallback now
  preserves numeric signs, checks finite/non-underflowing values, retains integer
  cycle counts and rejects invalid unit case or unknown compound units. The strict
  unit mode is opt-in; default normalization remained byte-equivalent on all 1,934
  frozen Markdown sources. No graph or extraction record was changed. See
  `docs/thesis_planning/2026-12-14-r4-template-numeric-fidelity.md`.

- **Plan evidence audit (2026-12-14)**: 47 requirements and 77 file references were
  checked against current artifacts. Counts, source hashes and local tests are distinct
  from human/scientific approval. Screening (51), triple audit (200) and figure-type
  (100) human labels remain empty. No final benchmark or release is certified. See
  `docs/thesis_planning/2026-12-14-plan-status-audit.md`.

- **Triple review row fidelity (2026-12-14)**: a separate 200-row review export
  preserves the prior draw and order while replacing 173 aggregated paragraph quotes
  with each measurement's own support-edge quote. Evidence IDs and all six conditions
  are retained. Original samples and human fields remain unchanged/blank; this is not
  a measured triple-precision result. See
  `outputs/audit/20261214-r3-audit-row-fidelity/REPORT.md`.

- **Screening review preparation (2026-12-14)**: the historical 51-row spot-check and a
  separate 52-paper stratified sample from the current primary registry now have local
  source-bound review materials. Forty-nine old IDs now point to different current PDF
  hashes and two are absent from the current registry; the two samples must not be pooled.
  All human labels remain blank, so screening accuracy is unknown. The new sample
  oversamples smaller classes and requires a prespecified weighting method for any
  population-level accuracy estimate. This package is an internal audit artifact; it
  does not change corpus membership or screening labels. See
  `outputs/audit/20261214-r1-screening-review-pack/REPORT.md`.

- **Triple source review preparation (2026-12-14)**: the preserved 200-row sample
  from the old v2 graph now has source contexts and 593 PDF page previews across 191
  papers. All matching prediction candidates are retained: 199 rows have one, and one
  row has two different sample candidates. Twenty-four quotations have only fragment
  suggestions. Human judgments remain blank; this package neither certifies triple
  precision nor evaluates the separate source-row graph. See
  `outputs/audit/20261214-r3-triple-review-pack/REPORT.md`.

- **Optional figure description index (2026-12-14)**: 99 existing VLM records are
  bound to the 100-image candidate catalog and its unchanged, empty human-review
  worksheet. F017 remains missing. A separate opt-in CPU index holds 105 dense
  windows and full BM25 documents; six descriptions exceed the local encoder's
  512-token limit and are covered by overlapping windows. Model descriptions and
  captions remain distinct, with sample/model/prompt/hash provenance preserved in
  citations and an explicit unvalidated status. Numeric extraction skips documents
  marked ineligible. The 99 Evidence nodes are isolated export sidecars, not
  experimental Measurement records or a completed Neo4j import. No retrieval
  quality metric, human approval or training was produced. See
  `docs/thesis_planning/2026-12-14-r2b-figure-index-contract.md`.


- **Original figure source review preparation (2026-12-14)**: the original 100-image
  sample and order across 51 papers are preserved. The local review package includes
  228 PDF page previews and 448 unique selected/sibling images with byte-level source
  bindings. Sibling images are context, not additional review samples. All 100 image
  judgments and 355 model-observation judgments are blank; the 99 existing model
  descriptions are initially collapsed and F017 remains missing. The 151 numeric
  observations are unverified model outputs, not validated experimental measurements
  or training labels. Original worksheet/captions/predictions were not modified.
  See `outputs/audit/20261214-r2b-source-review-pack/REPORT.md`.


- **Build-side vector material proposals (2026-12-14)**: local BGE-M3 encoded 5,275
  existing Material nodes on CPU. There are 8,202 same-family nearest-neighbor pairs;
  543 pass the fixed 0.90 threshold, covering 215 unresolved source materials. All
  review decisions remain blank, including the mandatory first 100. No real entity
  was merged and composition coverage remains unchanged. The separate approved-merge
  path preserves source-row Measurement identities, raw labels, conditions, quotes
  and hashes; approval was exercised only in synthetic tests. Similarity is not
  chemical identity or validated composition. See
  `docs/thesis_planning/2026-12-14-r3-vector-merge-contract.md`.


- **QA run identity and paired comparison (2026-12-14)**: new results bind the
  complete ordered benchmark, scoring contract, each item and actual system prompt,
  retaining answers, citations and observed token usage. Missing usage stays null;
  workflow-wide token/currency cost is not yet measured. Incomplete sets, reference
  changes and altered deterministic scores cannot enter the new paired comparison.
  Existing unbound outputs are preserved as historical artifacts. Validation used
  only a 12-question synthetic fixture and did not score real benchmark candidates
  or certify human rubrics. See `docs/thesis_planning/2026-12-14-r5-run-comparison-contract.md`.


- **Registry-bound retrieval snapshot (2026-12-14)**: an opt-in text snapshot now
  covers 2,136 papers under current screening labels (1,934 research, 115 reviews,
  87 computational papers), with 256,944 exact text slices from 183,040 source fields.
  The 117 off-topic papers and 15 duplicate registry entries are excluded from retrieval.
  Each slice retains paper/PDF identity, content-list item, JSON field pointer, physical
  page, character interval and hashes. Existing text, equations, raw HTML tables and
  figure captions are retained; no VLM description or measurement is generated. P2182
  remains explicitly incomplete. The snapshot has not replaced production indexes.
  S1 BM25 wiring passed technical checks with synthetic generation only; no human
  review or QA quality metric was produced. See
  `docs/thesis_planning/2026-12-14-retrieval-corpus-contract.md`.
