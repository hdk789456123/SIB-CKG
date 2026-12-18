"""Save immutable pre-C1 inventory before authorized edits; no models."""
from pathlib import Path
import csv
import hashlib
import json
import time
ROOT = Path.cwd()
OUT = ROOT / 'outputs/eval/r4/fix2-20261218'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()
def inventory(prefix):
    return {str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/prefix).rglob('*')) if p.is_file() and OUT not in p.parents}
target=OUT/'fix2_guard.json'
assert not target.exists()
mutable=['backend/infrastructure/tools/text2cypher.py','backend/infrastructure/graph/ontology.py','tests/infrastructure/tools/test_r4_tools.py','tests/workflows/test_graph_query_provenance.py']
protected={}
for prefix in ['data/gold','data/benchmark','data/kg','outputs/eval/r4','outputs/eval/r5','outputs/eval/r2b/batch5-20261218']:
    protected.update(inventory(prefix))
for name in ['.env','outputs/thesis/numbers.csv','scripts/eval_text2cypher_dev.py','scripts/score_text2cypher_execution.py','scripts/eval_text2cypher_dev_fix.py','scripts/score_text2cypher_execution_fix.py','scripts/verify_batch5.py','backend/infrastructure/tools/graph_tool.py','backend/infrastructure/ingestion/llm_extraction/client.py','backend/infrastructure/ai/model_usage.py','backend/infrastructure/tools/query_templates.py']:
    protected[name]=sha(ROOT/name)
docs=['docs/HANDOFF_CODEX.md','docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md','docs/thesis_planning/2026-12-15-ai-assisted-review-register.md','docs/thesis_planning/OPEN_QUESTIONS.md']
detail=ROOT/'outputs/thesis/numbers_detail.csv'
with detail.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
guard={'review_entry':'AI-R4-003','created_unix':time.time(),'protected_sha256':protected,'audit_sha256':inventory('outputs/audit'),'audit_dirs':sorted(str(p.relative_to(ROOT)) for p in (ROOT/'outputs/audit').rglob('*') if p.is_dir()),'mutable_code':{n:{'before_sha256':sha(ROOT/n),'reason':'User-authorized C1 prompt/retry rollback retaining JSON contract and scorer'} for n in mutable},'prior_docs':{n:(ROOT/n).read_text() for n in docs},'prior_detail_rows':rows,'prior_detail_sha256':sha(detail),'dev_sha256':sha(ROOT/'data/benchmark/v2/dev.jsonl'),'test_sha256':inventory('data/benchmark/v2')}
assert guard['dev_sha256']=='35ac088890c0f09c7670b1eda0e0c643cac9e0d6039b68318a3197a9637f67eb'
target.write_text(json.dumps(guard,ensure_ascii=False,indent=2)+'\n')
print(f'fix2_guard: protected_files={len(protected)}; audit_files={len(guard["audit_sha256"])}; mutable_files={len(mutable)}; prior_detail_rows={len(rows)}; API_calls=0')
