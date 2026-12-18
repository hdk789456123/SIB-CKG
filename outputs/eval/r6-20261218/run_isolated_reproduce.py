"""Run the unchanged make target in the APFS clone; deny network and original writes."""
import hashlib,json,os,shlex,shutil,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218';CLONE=ROOT.parent/'sib_ckg_r6-repro-20261218';PY='/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python'
assert json.loads((OUT/'clean_env_install_retry_status.json').read_text())['returncode']==0
assert json.loads((OUT/'clone_creation_status.json').read_text())['returncode']==0
assert CLONE.is_dir() and not CLONE.is_relative_to(ROOT)
SNAPSHOT=ROOT/'outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl'
assert hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()=='720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a'
night=CLONE/'outputs/overnight/r6-clean-repro-20261218';assert not night.exists()
# Keep all clone/audit/step1 evidence read-only too. Only the original entrypoint's
# newly generated graph/stats/data/state outputs elsewhere in the clone may be written.
profile='(version 1)\n(allow default)\n(deny network*)\n(deny file-write* (subpath '+json.dumps(str(ROOT))+'))\n(deny file-write* (subpath '+json.dumps(str(CLONE/'outputs/audit'))+'))\n(deny file-write* (subpath '+json.dumps(str(CLONE/'outputs/eval/r6-20261218'))+'))\n(deny file-write* (subpath "/opt/anaconda3/envs/sib-rag-py311"))\n'
(OUT/'reproduce_isolated.sb').write_text(profile)
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_DATASETS_OFFLINE='1',WANDB_MODE='disabled',CUDA_VISIBLE_DEVICES='',MPLBACKEND='Agg',MPLCONFIGDIR=str(CLONE/'outputs/overnight/r6-mpl-cache'))
# Confirm child scripts' project-root insertion takes precedence over the editable
# distribution location; no reinstallation or source rewrite is needed.
probe=[PY,'-c',"import backend,pathlib; print(pathlib.Path(backend.__file__).resolve())"]
p=subprocess.run(probe,cwd=CLONE,env=env,capture_output=True,text=True,check=True)
origin=p.stdout.strip();assert origin.startswith(str(CLONE)+'/'),f'editable path leak: {origin}'
cmd=['make','reproduce',f'PY={PY}',f'LORA_INPUT_SNAPSHOT={SNAPSHOT}','NIGHT_OUT=outputs/overnight/r6-clean-repro-20261218']
wrapped=['/usr/bin/sandbox-exec','-f',str(OUT/'reproduce_isolated.sb'),*cmd];start=time.time()
with (OUT/'reproduce_isolated.log').open('x') as f:
 f.write('WORKING_DIRECTORY: '+str(CLONE)+'\n');f.write('BACKEND_IMPORT_ORIGIN: '+origin+'\n');f.write('COMMAND: '+shlex.join(wrapped)+'\n');f.flush()
 p=subprocess.run(wrapped,cwd=CLONE,env=env,stdout=f,stderr=subprocess.STDOUT)
 f.write(f'\nR6_ISOLATED_REPRODUCE_RETURN_CODE={p.returncode}\n')
raw=json.loads((night/'status.json').read_text()) if (night/'status.json').exists() else None
archive=OUT/'isolated_reproduce_logs';archive.mkdir(exist_ok=False)
if raw:shutil.copy2(night/'status.json',archive/'status.json')
for f in sorted(night.glob('*.log')):shutil.copy2(f,archive/f.name)
r7={}
for part,names in [('lora_data',['data_summary.json','split_manifest.json','file_manifest.json']),('lora_source_audit',['audit.json'])]:
 base=night/part
 if base.exists():
  for name in names:
   f=base/name
   if f.is_file():
    (archive/part).mkdir(exist_ok=True);shutil.copy2(f,archive/part/name)
 r7[part]={'exists':base.is_dir(),'files':sum(1 for f in base.rglob('*') if f.is_file()) if base.is_dir() else 0}
 if part=='lora_data':r7[part]['jsonl_rows']={f.name:sum(1 for line in f.open() if line.strip()) for f in base.glob('*.jsonl')} if base.is_dir() else {}
 if part=='lora_source_audit' and (base/'audit.json').is_file():r7[part]['audit']=json.loads((base/'audit.json').read_text())
result={'review_entry':'AI-R6-002','clone':str(CLONE),'command':cmd,'wrapper_command':wrapped,'returncode':p.returncode,'elapsed_seconds':round(time.time()-start,3),'backend_import_origin':origin,'editable_install_handling':'unchanged install points to original; clone cwd and scripts PROJECT_ROOT/sys.path select byte-identical cloned package; original writes blocked externally','status':raw.get('status') if raw else 'missing_status','preview':bool(raw and ('preview' in raw.get('status','') or raw.get('extraction',{}).get('remaining',0)>0)),'completed':p.returncode==0 and raw is not None and raw.get('status')=='completed_offline_jobs','stages':raw.get('stages',[]) if raw else [],'completed_stages':sum(s.get('status')=='completed' for s in raw.get('stages',[])) if raw else 0,'raw_status':raw,'R7_data_preparation':r7,'API_calls':0,'GPU':0,'cost_CNY':0,'network_policy':'denied for entire reproduce subprocess tree','original_repository_writes':'denied for entire reproduce subprocess tree','copied_logs':[str(p.relative_to(ROOT)) for p in sorted(archive.rglob('*')) if p.is_file()]}
(OUT/'reproduce_isolated_status.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(f'isolated_reproduce: returncode={p.returncode}; status={result["status"]}; preview={result["preview"]}; completed_stages={result["completed_stages"]}/{len(result["stages"])}; API_calls=0; GPU=0')
