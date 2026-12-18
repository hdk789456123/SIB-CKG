"""Capture original project and old environment before AI-R6-002; no credentials copied to report."""
import hashlib,json,subprocess,time
from pathlib import Path
ROOT=Path.cwd();OUT=ROOT/'outputs/eval/r6-20261218'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
assert not (OUT/'step2_guard.json').exists()
step1=json.loads((OUT/'step1_guard.json').read_text())
existing_r6={str(p.relative_to(ROOT)):sha(p) for p in OUT.rglob('*') if p.is_file() and p.name!='prepare_step2_guard.py'}
protected={}
for base in ['backend','scripts','tests','data','outputs/audit','outputs/eval/r4','outputs/eval/r5','outputs/eval/r2b/batch5-20261218']:
 for p in sorted((ROOT/base).rglob('*')):
  if p.is_file() and '__pycache__' not in p.parts:protected[str(p.relative_to(ROOT))]=sha(p)
for n in ['.env','Makefile','pyproject.toml','requirements.txt','environment.yml','outputs/thesis/numbers.csv','outputs/overnight/latest.json']:
 protected[n]=sha(ROOT/n)
allowed=step1['allowed_docs'];env=Path('/opt/anaconda3/envs/sib-rag-py311')
index=subprocess.run(['git','ls-files','--stage','-z'],capture_output=True,check=True).stdout
(OUT/'step2_original_index.bin').write_bytes(index)
tracked=subprocess.run(['git','ls-files','-z'],capture_output=True,check=True).stdout.decode().split('\0')
g={'review_entry':'AI-R6-002','date':'2026-12-18','created_unix':time.time(),'root':str(ROOT),'clone_path':str(ROOT.parent/'sib_ckg_r6-repro-20261218'),'existing_r6_sha256':existing_r6,'protected_sha256':protected,'allowed_docs':allowed,'before_docs':{n:(ROOT/n).read_text() for n in allowed},'ledger_before_sha256':sha(ROOT/'outputs/thesis/numbers_detail.csv'),'ledger_before_bytes':(ROOT/'outputs/thesis/numbers_detail.csv').stat().st_size,'original_environment_metadata':{str(p):sha(p) for p in (env/'conda-meta').rglob('*') if p.is_file()},'original_environment_packages':json.loads(subprocess.run([str(env/'bin/python'),'-m','pip','list','--format=json'],capture_output=True,text=True,check=True).stdout),'tracked_before_sha256':{n:sha(ROOT/n) for n in tracked if n and (ROOT/n).is_file()},'original_index_sha256':hashlib.sha256(index).hexdigest(),'head_before':subprocess.run(['git','rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip(),'branch':subprocess.run(['git','branch','--show-current'],capture_output=True,text=True,check=True).stdout.strip(),'audit_dirs':sorted(str(p.relative_to(ROOT)) for p in (ROOT/'outputs/audit').rglob('*') if p.is_dir()),'existing_usage_files':sorted(str(p.relative_to(ROOT)) for p in (ROOT/'outputs').rglob('*') if p.is_file() and ('usage' in p.parts or p.name.startswith('call-'))),'naming_policy':'preserve step1 quality_gates/verification/delivery_manifest; write *_step2.* successors','API_calls':0,'GPU':0,'cost_CNY':0}
(OUT/'step2_guard.json').write_text(json.dumps(g,ensure_ascii=False,indent=2)+'\n')
print(f'step2_guard: protected_files={len(protected)}; step1_files={len(existing_r6)}; branch={g["branch"]}; API_calls=0')
