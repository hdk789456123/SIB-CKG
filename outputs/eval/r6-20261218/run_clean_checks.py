"""Run unchanged local entry points in the new environment; retain real failures."""
import importlib.metadata
import json,os,shlex,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218';PY='/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python'
assert json.loads((OUT/'install_status.json').read_text())['pip_install'].get('returncode') is not None, 'wait for pip terminal status'
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CUDA_VISIBLE_DEVICES='',MPLBACKEND='Agg')
# Do not alter the installed distribution or borrow packages from the old environment.
status={}
for name,cmd in [('lint',['make','lint',f'PY={PY}']),('test',[PY,'-m','pytest','-q'])]:
 start=time.time();log=OUT/f'clean_env_{name}.log'
 with log.open('x') as f:
  f.write('COMMAND: '+shlex.join(cmd)+'\n');f.flush()
  p=subprocess.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
  f.write(f'\nR6_RETURN_CODE={p.returncode}\n')
 status[name]={'command':cmd,'returncode':p.returncode,'elapsed_seconds':round(time.time()-start,3),'log':str(log.relative_to(ROOT))}
 (OUT/'clean_checks_status.json').write_text(json.dumps(status,indent=2)+'\n')
 print(f'clean_{name}: returncode={p.returncode}',flush=True)
# The production target has no read-only/no-R7 option. Enforce the user's hard
# boundary externally without changing its code or replacing any stage.
night=ROOT/'outputs/overnight/r6-clean-20261218-ai-r6-001';assert not night.exists()
profile='''(version 1)
(allow default)
(deny network*)
(deny file-write* (require-all (subpath %s) (require-not (subpath %s))))
'''%(json.dumps(str(ROOT)),json.dumps(str(night)))
(OUT/'reproduce_readonly.sb').write_text(profile)
snapshot='outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl'
cmd=['make','reproduce',f'PY={PY}',f'LORA_INPUT_SNAPSHOT={ROOT/snapshot}',f'NIGHT_OUT={night.relative_to(ROOT)}']
wrapped=['/usr/bin/sandbox-exec','-f',str(OUT/'reproduce_readonly.sb'),*cmd]
start=time.time()
with (OUT/'clean_env_reproduce.log').open('x') as f:
 f.write('COMMAND: '+shlex.join(wrapped)+'\n');f.flush()
 p=subprocess.run(wrapped,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
 f.write(f'\nR6_RETURN_CODE={p.returncode}\n')
raw=json.loads((night/'status.json').read_text()) if (night/'status.json').exists() else None
text=(OUT/'clean_env_reproduce.log').read_text()
result={'command':cmd,'wrapper_command':wrapped,'returncode':p.returncode,'elapsed_seconds':round(time.time()-start,3),'network_policy':'deny all network in reproduce subprocess tree','write_policy':'deny project writes except the new NIGHT_OUT directory; unchanged production target','night_out':str(night.relative_to(ROOT)),'input_snapshot':snapshot,'preview':bool(raw and raw.get('status')=='preview_with_open_items'),'stages':raw.get('stages',[]) if raw else [],'raw_status':raw,'failure_is_preview':False,'completed':p.returncode==0,'R7_data_preparation':'not_started','API_calls':0,'GPU':0,'cost_CNY':0,'blocked_reason':'unchanged make reproduce first saves latest.json and historical document blocks, incompatible with this step read-only/three-line constraints; later LoRA preparation is also out of scope' if 'Operation not permitted' in text else 'see raw log'}
(OUT/'clean_env_reproduce_status.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(f'clean_reproduce: returncode={p.returncode}; preview={result["preview"]}; completed_stages={len(result["stages"])}; API_calls=0; R7=not_started')
