"""Read-only integrity/acceptance checks for AI-R6-002; preserve first-step evidence."""
import csv,hashlib,io,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def load(name):return json.loads((OUT/name).read_text())
def inv(base):return {str(p.relative_to(ROOT)) for p in (ROOT/base).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
def verify():
 g=load('step2_guard.json');changed=[]
 for n,v in g['protected_sha256'].items():
  if not (ROOT/n).is_file() or sha(ROOT/n)!=v:changed.append(n)
 assert not changed,f'protected changed: {changed}'
 for n,v in g['existing_r6_sha256'].items():assert sha(ROOT/n)==v,f'step1 changed: {n}'
 bases=['backend','scripts','tests','data','outputs/audit','outputs/eval/r4','outputs/eval/r5','outputs/eval/r2b/batch5-20261218']
 current=set().union(*(inv(b) for b in bases));before={n for n in g['protected_sha256'] if any(n.startswith(b+'/') for b in bases)}
 assert current==before,f'protected files added={current-before}; removed={before-current}'
 dirs=sorted(str(p.relative_to(ROOT)) for p in (ROOT/'outputs/audit').rglob('*') if p.is_dir());assert dirs==g['audit_dirs']
 for n,v in g['original_environment_metadata'].items():assert sha(Path(n))==v
 packages=json.loads(subprocess.run(['/opt/anaconda3/envs/sib-rag-py311/bin/python','-m','pip','list','--format=json'],capture_output=True,text=True,check=True).stdout);assert packages==g['original_environment_packages']
 print(f'step2_protected: files={len(g["protected_sha256"])}; changed=0; step1_files={len(g["existing_r6_sha256"])}; step1_changed=0; audit_added=0; old_environment_changed=0',flush=True)
 allowed=set(g['allowed_docs'])|{'outputs/thesis/numbers_detail.csv'}
 tracked_changed=[n for n,v in g['tracked_before_sha256'].items() if not (ROOT/n).is_file() or sha(ROOT/n)!=v];assert set(tracked_changed)<=allowed,f'unauthorized tracked changes: {set(tracked_changed)-allowed}'
 for n in ['docs/HANDOFF_CODEX.md','docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md']:
  b=g['before_docs'][n].splitlines(keepends=True);a=(ROOT/n).read_text().splitlines(keepends=True)
  assert b[:1]==a[:1] and b[4:]==a[4:],f'historical status changed: {n}'
  assert a[1]=='日期：2026-12-18\n' and a[2].startswith('当前批次：6（第二步）')
 # OPEN_QUESTIONS insertions belong at the ends of existing entries; removing
 # exactly registered appended text must reproduce all prior bytes.
 updates=load('document_updates_step2.json')
 for n,entry in updates.items():
  original=g['before_docs'][n];actual=(ROOT/n).read_text()
  if entry.get('insertions'):
   for addition in entry['insertions']:assert addition in actual;actual=actual.replace(addition,'',1)
   assert actual==original,f'original document text changed: {n}'
  elif entry.get('append_text'):assert actual==original+entry['append_text']
 usage=[str(p.relative_to(ROOT)) for p in (ROOT/'outputs').rglob('*') if p.is_file() and ('usage' in p.parts or p.name.startswith('call-'))]
 assert set(usage)==set(g['existing_usage_files']),'new original-repository API usage'
 install=load('clean_env_install_retry_status.json');checks=load('clean_checks_retry_status.json');repro=load('reproduce_isolated_status.json');q=load('quality_gates_step2.json')
 assert len(install['attempts'])<=3
 for a in install['attempts']:assert a['command']==['/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python','-m','pip','install','-e','.[dev,research]']
 assert f'INSTALL_ATTEMPT_{len(install["attempts"])}_RETURN_CODE={install["returncode"]}' in (OUT/'clean_env_install_retry.log').read_text()
 for n in ['lint','test']:
  assert f'R6_STEP2_{n.upper()}_RETURN_CODE={checks[n]["returncode"]}' in (OUT/f'clean_env_{n}_retry.log').read_text()
 assert f'R6_ISOLATED_REPRODUCE_RETURN_CODE={repro["returncode"]}' in (OUT/'reproduce_isolated.log').read_text()
 clone=Path(repro['clone']);assert clone!=ROOT and not clone.is_relative_to(ROOT)
 night=clone/'outputs/overnight/r6-clean-repro-20261218'
 raw=json.loads((night/'status.json').read_text());assert repro['raw_status']==raw
 assert sha(night/'status.json')==sha(OUT/'isolated_reproduce_logs/status.json')
 for p in night.glob('*.log'):assert sha(p)==sha(OUT/'isolated_reproduce_logs'/p.name)
 for base in ['backend','scripts']:
  for p in (ROOT/base).rglob('*.py'):assert sha(p)==sha(clone/p.relative_to(ROOT)),f'clone code differs: {p}'
 links=load('clone_source_path_bindings.json')
 for row in links['input_links']:
  dest=Path(row['clone_input']);assert dest.is_symlink() and str(dest.resolve())==row['resolves_to']
  for n,v in row['files_sha256'].items():assert sha(dest/n)==v
 assert '(deny network*)' in (OUT/'reproduce_isolated.sb').read_text()
 assert str(ROOT) in (OUT/'reproduce_isolated.sb').read_text()
 accept=install['returncode']==0 and all(checks[n]['returncode']==0 for n in ['lint','test'])
 reproduce=bool(repro['returncode']==0 and not repro['preview'] and raw.get('status')=='completed_offline_jobs')
 assert (q['clean_environment_acceptance']=='pass')==accept
 assert (q['reproduce_acceptance']=='pass')==reproduce
 assert q['gates']['remote_CI']['status']=='not_run' and q['gates']['v1.0-thesis_tag']['lifecycle']=='not_created'
 assert q['API_calls']==q['GPU']==q['cost_CNY']==0
 if repro['R7_data_preparation']['lora_source_audit'].get('audit'):
  audit=repro['R7_data_preparation']['lora_source_audit']['audit']
  assert audit['api_calls']==0 and audit['training_authorized'] is False and audit['gpu_training'] is False
 ledger=load('ledger_provenance_step2.json');p=ROOT/'outputs/thesis/numbers_detail.csv';data=p.read_bytes()
 assert hashlib.sha256(data[:g['ledger_before_bytes']]).hexdigest()==g['ledger_before_sha256']
 assert sha(p)==ledger['after_sha256']
 allrows=list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))));assert len(allrows)-ledger['before_rows']==ledger['added_rows']
 for row in ledger['rows']:
  source=ROOT/row['source_file'];assert sha(source)==row['source_sha256']
  value=json.loads(source.read_text())
  for k in row['source_pointer'].strip('/').split('/'):value=value[int(k)] if isinstance(value,list) else value[k]
  assert str(value)==str(row['value'])
 current_index=subprocess.run(['git','ls-files','--stage','-z'],capture_output=True,check=True).stdout
 assert hashlib.sha256(current_index).hexdigest()==g['original_index_sha256'],'pre-existing staged index changed'
 assert subprocess.run(['git','rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()==g['head_before'],'unexpected local commit despite failed clean gate'
 assert not subprocess.run(['git','ls-files','--','.env'],capture_output=True,text=True,check=True).stdout.strip()
 assert not subprocess.run(['git','tag','--list','v1.0-thesis'],capture_output=True,text=True,check=True).stdout.strip()
 m=load('delivery_manifest_step2.json')
 for n,v in m['artifacts_sha256'].items():assert sha(ROOT/n)==v,f'delivery changed: {n}'
 result={'review_entry':'AI-R6-002','verification_status':'pass','protected_changes':0,'step1_changes':0,'old_environment_changes':0,'clean_environment_acceptance':'pass' if accept else 'fail','reproduce_acceptance':'pass' if reproduce else 'fail','install_returncode':install['returncode'],'lint_returncode':checks['lint']['returncode'],'pytest_returncode':checks['test']['returncode'],'reproduce_returncode':repro['returncode'],'preview':repro['preview'],'completed_stages':repro['completed_stages'],'API_calls':0,'GPU':0,'cost_CNY':0,'remote_CI':'not_run','tag':'not_created','ledger_added_rows':ledger['added_rows'],'tracked_changed':tracked_changed}
 print(f'step2_gates: install_rc={install["returncode"]}; lint_rc={checks["lint"]["returncode"]}; pytest_rc={checks["test"]["returncode"]}; reproduce_rc={repro["returncode"]}; preview={repro["preview"]}; completed_stages={repro["completed_stages"]}',flush=True)
 print(f'R6_STEP2_EVIDENCE_VALID=True; clean_environment_acceptance={result["clean_environment_acceptance"]}; reproduce_acceptance={result["reproduce_acceptance"]}; remote_CI=not_run; tag=not_created',flush=True)
 return result
if __name__=='__main__':print(json.dumps(verify(),ensure_ascii=False))
