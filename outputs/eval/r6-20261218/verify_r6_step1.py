"""Read-only R6 step1 verifier. A valid record of failure is not a passed quality gate."""
from __future__ import annotations
import csv,difflib,hashlib,io,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'outputs/eval/r6-20261218'

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def inventory(base):
 return {str(p.relative_to(ROOT)) for p in (ROOT/base).rglob('*') if p.is_file() and '__pycache__' not in p.parts}

def load(name):return json.loads((OUT/name).read_text())

def readcsv(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def verify():
 g=load('step1_guard.json');ledger=load('ledger_provenance.json');problems=[]
 for name,expected in g['protected_sha256'].items():
  if name=='outputs/thesis/numbers_detail.csv':continue
  p=ROOT/name
  if not p.is_file() or sha(p)!=expected:problems.append(name)
 assert not problems, f'protected bytes changed: {problems}'
 print(f"protected_sha256: files={len(g['protected_sha256'])-1}; changed=0",flush=True)
 bases=['backend','scripts','tests','data','outputs/audit','outputs/eval/r4','outputs/eval/r5','outputs/eval/r2b/batch5-20261218']
 now=set().union(*(inventory(b) for b in bases))
 old={n for n in g['protected_sha256'] if any(n.startswith(b+'/') for b in bases)}
 assert now==old, f'protected inventory changed: added={sorted(now-old)[:15]}; removed={sorted(old-now)[:15]}'
 dirs=sorted(str(p.relative_to(ROOT)) for p in (ROOT/'outputs/audit').rglob('*') if p.is_dir())
 assert dirs==g['audit_dirs'],'audit directories changed'
 print(f"protected_inventory: files={len(now)}; added=0; removed=0; audit_dirs_added=0",flush=True)
 allowed=set(g['allowed_docs'])|{'outputs/thesis/numbers_detail.csv'}
 changed=[n for n,v in g['tracked_before_sha256'].items() if not (ROOT/n).is_file() or sha(ROOT/n)!=v]
 assert set(changed)<=allowed, f'unauthorized tracked changes: {set(changed)-allowed}'
 for name in ['docs/HANDOFF_CODEX.md','docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md']:
  before=g['before_docs'][name].splitlines(keepends=True);after=(ROOT/name).read_text().splitlines(keepends=True)
  assert before[:1]==after[:1] and before[4:]==after[4:],f'historical text changed: {name}'
  assert after[1]=='日期：2026-12-18\n' and after[2].startswith('当前批次：6（第一步）') and after[3].startswith('剩余待决项数：23')
 for name in ['docs/thesis_planning/OPEN_QUESTIONS.md','docs/thesis_planning/2026-12-15-ai-assisted-review-register.md']:
  assert (ROOT/name).read_text().startswith(g['before_docs'][name]),f'non-append document edit: {name}'
 assert '## OQ-R6-001' in (ROOT/'docs/thesis_planning/OPEN_QUESTIONS.md').read_text()
 assert '## OQ-R6-002' in (ROOT/'docs/thesis_planning/OPEN_QUESTIONS.md').read_text()
 assert '## AI-R6-001' in (ROOT/'docs/thesis_planning/2026-12-15-ai-assisted-review-register.md').read_text()
 text=''
 for n,before in g['before_docs'].items():
  text+=''.join(difflib.unified_diff(before.splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='after/'+n))
 assert (OUT/'docs_diff.md').read_text().endswith('```diff\n'+text+'```\n'),'doc diff does not reproduce'
 print(f'document_changes: allowed_docs={len(set(changed)&set(g["allowed_docs"]))}; historical_status_block_changes=0; new_OQ=2; remaining=23',flush=True)
 data=(ROOT/'outputs/thesis/numbers_detail.csv').read_bytes();prefix=data[:ledger['before_bytes']]
 assert hashlib.sha256(prefix).hexdigest()==ledger['before_sha256']==g['protected_sha256']['outputs/thesis/numbers_detail.csv']
 assert sha(ROOT/'outputs/thesis/numbers_detail.csv')==ledger['after_sha256']
 allrows=readcsv(ROOT/'outputs/thesis/numbers_detail.csv');appended=allrows[ledger['before_rows']:]
 assert len(appended)==ledger['added_rows']==3
 gates=load('quality_gates.json')
 for r,pr in zip(appended,ledger['rows']):
  assert all(str(pr[k])==r[k] for k in r)
  assert sha(ROOT/r['source_file'])==pr['source_sha256'] if 'source_sha256' in pr else sha(ROOT/r['source_file'])==ledger['source_sha256']
  value=gates[pr['source_pointer'][1:]];assert str(value)==r['value']
 print('ledger_append: detail_added=3; previous_bytes_changed=0; numbers_csv_changed=0',flush=True)
 # No model calls: every command was local packaging/checks; reproduce was denied all
 # network before it could construct any research stage. Also verify no new usage files.
 existing=set(g['existing_file_inventory'])
 new_usage=[str(p.relative_to(ROOT)) for p in (ROOT/'outputs').rglob('*') if p.is_file() and ('usage' in p.parts or p.name.startswith('call-')) and str(p.relative_to(ROOT)) not in existing and OUT not in p.parents]
 assert not new_usage,f'new usage artifacts: {new_usage[:10]}'
 profile=(OUT/'reproduce_readonly.sb').read_text();assert '(deny network*)' in profile
 install=load('install_status.json');checks=load('clean_checks_status.json');repro=load('clean_env_reproduce_status.json')
 assert install['conda_create']['returncode']==0 and install['pip_install']['returncode']==1
 log=(OUT/'clean_env_install.log').read_text();assert 'pip_install_returncode=1' in log and 'ConnectTimeoutError' in log and 'pypi.org' in log
 for name,module,rc in [('lint','ruff',2),('test','pytest',1)]:
  log=(OUT/f'clean_env_{name}.log').read_text();assert f'No module named {module}' in log and f'R6_RETURN_CODE={rc}' in log and checks[name]['returncode']==rc
  assert '/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python' in log
  assert ' passed' not in log
 log=(OUT/'clean_env_reproduce.log').read_text()
 assert repro['returncode']==2 and 'R6_RETURN_CODE=2' in log and 'PermissionError' in log and 'latest.json' in log
 assert repro['preview'] is False and repro['stages']==[] and repro['raw_status']['status']=='failed'
 assert repro['wrapper_command'][:2]==['/usr/bin/sandbox-exec','-f']
 night=ROOT/repro['night_out'];assert sorted(p.name for p in night.iterdir())==['status.json']
 assert json.loads((night/'status.json').read_text())==repro['raw_status']
 assert repro['raw_status']['r7']['training_authorized'] is False
 assert all(gates[k]==0 for k in ['API_calls','GPU','cost_CNY'])
 assert gates['gates']['remote_CI']['status']=='not_run' and gates['gates']['v1.0-thesis_tag']['lifecycle']=='not_created' and gates['gates']['R7_data_preparation']['lifecycle']=='not_started'
 assert gates['clean_environment_acceptance']=='fail' and gates['quality_certified'] is False
 assert all(v['status'] in {'pass','fail','not_run'} for v in gates['gates'].values())
 tags=subprocess.run(['git','tag','--list','v1.0-thesis'],cwd=ROOT,capture_output=True,text=True,check=True);assert not tags.stdout.strip()
 print('execution_logs: conda_rc=0; pip_rc=1; lint_rc=2; pytest_rc=1; reproduce_rc=2; preview=False; stages=0',flush=True)
 print('scope: new_API_usage_files=0; API_calls=0; GPU=0; cost_CNY=0; benchmark_test_runs=0; R5_runs=0; tag=not_created; R7=not_started',flush=True)
 for name,expected in g['original_env_metadata_sha256'].items():assert sha(Path(name))==expected,f'old environment metadata changed: {name}'
 old_packages=subprocess.run(['/opt/anaconda3/envs/sib-rag-py311/bin/python','-m','pip','list','--format=json'],capture_output=True,text=True,check=True)
 assert json.loads(old_packages.stdout)==g['original_env_pip_packages'],'old environment packages changed'
 print('original_environment: metadata_changed=0; package_inventory_changed=0',flush=True)
 facts=load('document_source_facts.json')
 assert facts['corpus']==json.loads((ROOT/'data/processed/corpus_summary.json').read_text())
 assert facts['corpus']['primary_papers']==2253 and len(readcsv(ROOT/'data/gold/papers.csv'))==30 and len(readcsv(ROOT/'data/gold/measurements.csv'))==616
 for split,n in [('dev',29),('test',95)]:
  rows=[json.loads(l) for l in (ROOT/f'data/benchmark/v2/{split}.jsonl').read_text().splitlines()];assert len(rows)==n and all(r['verified']==1 for r in rows)
 assert facts['graph']['nodes']==51091 and facts['graph']['edges']==106626 and facts['graph']['labels']['Measurement']==34942
 source=ROOT/facts['snapshot']['path'];assert sha(source)==facts['snapshot']['sha256']=='720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a'
 freeze=json.loads((ROOT/'outputs/eval/r4/repeat-20261218/text2cypher_execution_freeze.json').read_text())
 assert freeze['prompt_sha256']==facts['prompt_sha256']=='339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28'
 for n,expected in freeze['code_sha256'].items():assert sha(ROOT/n)==expected,f'C1 code changed: {n}'
 cards='\n'.join((ROOT/n).read_text() for n in ['docs/DATA_CARD.md','docs/PROMPT_CARD.md','README.md'])
 for needle in ['616','524','v2.4-material-hygiene','13.8','7.2',facts['prompt_sha256'],'invalid_output','disable_thinking=true']:
  assert needle in cards,f'missing document fact: {needle}'
 for target in ['lint','test','reproduce','assets','status']:assert f'| `{target}` |' in (ROOT/'README.md').read_text()
 manifest=load('delivery_manifest.json')
 for n,expected in manifest['artifacts_sha256'].items():assert sha(ROOT/n)==expected,f'delivery artifact changed: {n}'
 assert set(manifest['changed_existing_files'])==set(changed)
 print('document_sources: frozen_facts_matched=True; make_targets=5; C1_unchanged=True',flush=True)
 print('R6_STEP1_EVIDENCE_VALID=True; clean_environment_acceptance=fail; remote_CI=not_run',flush=True)
 return {'verification_status':'pass','meaning':'evidence integrity and authorized scope, not clean-environment acceptance','clean_environment_acceptance':'fail','protected_files_checked':len(g['protected_sha256'])-1,'protected_changes':0,'allowed_doc_changes':len(set(changed)&set(g['allowed_docs'])),'changed_existing_files':changed,'detail_rows_added':3,'new_API_usage_files':0,'API_calls':0,'GPU':0,'cost_CNY':0,'remote_CI':'not_run','tag':'not_created','R7':'not_started','new_open_questions':['OQ-R6-001','OQ-R6-002'],'remaining_open_questions':23}

if __name__=='__main__':
 try: result=verify()
 except Exception as exc:
  print(f'R6_STEP1_EVIDENCE_VALID=False; {type(exc).__name__}: {exc}',flush=True);raise
 print(json.dumps(result,ensure_ascii=False))
