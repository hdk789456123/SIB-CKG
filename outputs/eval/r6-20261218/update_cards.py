"""Apply documentation-only current-state corrections backed by frozen artifacts."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=ROOT/'docs/DATA_CARD.md';s=p.read_text()
s=s.replace('# Data card: sodium-ion cathode performance database (draft)','# Data card: sodium-ion cathode performance database')
s=s.replace('Filled in as the corpus is frozen; numbers come from `data/processed/corpus_summary.json`\nand `data/kg/<version>/kg_stats.json`, never typed by hand.', '''Current snapshot checked on 2026-12-18 (AI-R6-001). Sources are the frozen files below;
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
  does not establish retrieval quality or a change to the default application settings.''')
s=s.replace('''- **Gold standard**: `data/gold/` (30 papers, 572 measurements; dev 102 / test 470).
  Existing signed corrections were applied on 2026-12-12. Conditions still differ on 51 of
  113 reannotated matched records; the gold dataset is not frozen. Reported F1=1.000 is
  reconciled value/material agreement and does not measure condition agreement or original blind IAA.''','''- **Gold standard**: `data/gold/versions/r0-final-20261215-v1/` (30 papers,
  616 measurements; dev 116 / test 500; paper split dev 5 / test 25). Frozen with
  disclosed scientific ambiguities, using AI-assisted review (AI-R0-008/009).
  Historical 572-row results and reconciled F1=1.000 are not scores on this freeze;
  neither establishes condition agreement or original blind IAA. Use both 616/524 scopes.''')
s=s.replace('graph precision still requires a human triple audit. Historical outputs remain preserved.','the existing AI-assisted 200-triple review does not substitute for independent human certification. Historical outputs remain preserved.')
p.write_text(s)
p=ROOT/'docs/PROMPT_CARD.md';s=p.read_text()
s=s.replace('| figure_v1 | `.../prompts/figure_v1.md` | 图表理解：图类型、坐标轴、数据点读数 | 未调优（需先人工标注 100 张图的类型与读数） |','| figure_v1 | `.../prompts/figure_v1.md` | 图表理解：图类型、坐标轴、数据点读数 | 100张图类型已有AI辅助标签（AI-R2B-001）；不是人工标注，读数未认证 |\n| Text2Cypher C1 | `backend/infrastructure/tools/text2cypher.py` SYSTEM_PROMPT/FEW_SHOT + ontology schema | 单组件只读查询；固定2条例子 | 仅dev29开发；AI-R4-003/004，不用于重跑R5/test |')
s=s.replace('''Known limits: grounding checks lexical/numeric support, not material/condition attribution;
figure descriptions are not yet integrated into the production index; visual accuracy and
human triple precision have not been measured.''','''Known limits: grounding checks lexical/numeric support, not material/condition attribution.
The optional figure-description index exists; it has not replaced the production default.
Figure-type and triple scores now have AI-assisted review evidence (88/100 and 148/200);
independent human-reviewed precision and figure numeric-reading accuracy remain uncertified.

## 当前 Text2Cypher C1（2026-12-18，AI-R6-001 核对）

SYSTEM_PROMPT SHA256: `339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28`。
来源：`outputs/eval/r4/repeat-20261218/text2cypher_execution_freeze.json`；
文件内code SHA绑定生产组件、ontology与评分器。模型为`qwen4-max`，temperature=0.0，
disable_thinking=true，max_output_tokens=4096，max_repairs=1；配置与AI-R4-003相同。
C1恢复AI-R4-001原提示词、2条few-shot和原schema文本（未写mentions数组提示），
保留AI-R4-002的invalid_output契约、显式null和来源限定gold formula评分。

已识别失败模式：模型返回JSON数组/结果行而非含cypher键的单一对象；
call_json默认最多2次JSON重试耗尽后记invalid_output，不能当正确拒答。
仅对象`{"cypher": null}`才为显式unanswerable；成功查询无行另按冻结评分规则核对。
一次call_json计一次逻辑attempt，内部API重试另逐请求记用量，两个计数不能混报。
Material.mentions为数组但C1提示未说明，直接toLower数组的Neo4j类型错误仍是已知限制；
本步不据此调整提示。五轮结果用均值±样本SD与逐轮明细，不择优、不据单轮归因；
见`outputs/eval/r4/repeat-20261218/repeat_summary.json`及OQ-R4-002。

以下2026-12-14段落是当日工程记录；当时的“未评测/待冻结”不覆盖批次2和AI-R4-004的后续证据。''')
s=s.replace('所有prompt效果结论仍待独立的人工/模型评测；原test结果和旧缓存保留。','当前R5正式结果与R4 dev五轮诊断均已有冻结证据；AI辅助评价和开发集诊断仍不构成独立人工认证。原test结果和旧缓存保留。')
p.write_text(s)
print('document_cards_updated=2; data_changes=0; prompt_changes=0')
