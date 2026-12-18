"""Capture pre-step source, data, historical outputs and original environment; no API."""
from pathlib import Path
import hashlib,json,subprocess,time
ROOT=Path.cwd();OUT=ROOT/'outputs/eval/r6-20261218'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def inv(base):
 return {str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/base).rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
assert not (OUT/'step1_guard.json').exists()
protected={}
for base in ['backend','scripts','tests','data','outputs/audit','outputs/eval/r4','outputs/eval/r5','outputs/eval/r2b/batch5-20261218']:
 protected.update(inv(base))
for name in ['.env','Makefile','pyproject.toml','requirements.txt','environment.yml','outputs/thesis/numbers.csv','outputs/thesis/numbers_detail.csv','outputs/overnight/latest.json']:
 protected[name]=sha(ROOT/name)
allowed=['README.md','docs/DATA_CARD.md','docs/PROMPT_CARD.md','docs/HANDOFF_CODEX.md','docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md','docs/thesis_planning/2026-12-15-ai-assisted-review-register.md','docs/thesis_planning/OPEN_QUESTIONS.md']
env=Path('/opt/anaconda3/envs/sib-rag-py311')
meta={str(p):sha(p) for p in sorted((env/'conda-meta').rglob('*')) if p.is_file()}
pip_old=subprocess.run([str(env/'bin/python'),'-m','pip','list','--format=json'],capture_output=True,text=True,check=True)
tracked=subprocess.run(['git','ls-files','-z'],capture_output=True,check=True).stdout.decode().split('\0')
tracked_sha={n:sha(ROOT/n) for n in tracked if n and (ROOT/n).is_file() and not n.startswith('frontend/node_modules/')}
existing={str(p.relative_to(ROOT)) for p in ROOT.rglob('*') if p.is_file() and '.git' not in p.parts and 'node_modules' not in p.parts and '__pycache__' not in p.parts and OUT not in p.parents}
g={'date':'2026-12-18','review_entry':'AI-R6-001','created_unix':time.time(),'protected_sha256':protected,'tracked_before_sha256':tracked_sha,'existing_file_inventory':sorted(existing),'allowed_docs':allowed,'before_docs':{n:(ROOT/n).read_text() for n in allowed},'audit_dirs':sorted(str(p.relative_to(ROOT)) for p in (ROOT/'outputs/audit').rglob('*') if p.is_dir()),'original_env_metadata_sha256':meta,'original_env_pip_packages':json.loads(pip_old.stdout),'planned_clean_env':'/opt/anaconda3/envs/sib-rag-clean-20261218','API_calls':0,'GPU_training':False,'model_cost_CNY':0,'remote_CI':'not_run'}
(OUT/'step1_guard.json').write_text(json.dumps(g,ensure_ascii=False,indent=2)+'\n')
print(f"r6_guard: protected_files={len(protected)}; tracked_files={len(tracked_sha)}; original_env_metadata={len(meta)}; allowed_docs={len(allowed)}; API_calls=0")
