"""Run actual unchanged lint and software tests in the clean environment after install."""
import json,os,shlex,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218';PY='/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python'
install=json.loads((OUT/'clean_env_install_retry_status.json').read_text());assert install['returncode']==0, 'installation must succeed before verification'
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',MPLBACKEND='Agg',CUDA_VISIBLE_DEVICES='')
# Default unit suite must not opt in to writable live-Neo4j integration tests.
assert not env.get('NEO4J_PASSWORD'), 'do not run live writable database integration tests'
versions="""import sys,importlib.metadata as m
print('python_executable='+sys.executable)
print('python_version='+sys.version)
for name in ['pip','pytest','pytest-asyncio','ruff','neo4j','shap','numpy','pandas','scipy','scikit-learn','matplotlib','torch','transformers','langchain','sib-ckg']:
 try: print(name+'='+m.version(name))
 except m.PackageNotFoundError: print(name+'=NOT_INSTALLED')
"""
with (OUT/'clean_env_versions_retry.txt').open('x') as f:subprocess.run([PY,'-c',versions],env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
with (OUT/'clean_env_freeze_retry.txt').open('x') as f:subprocess.run([PY,'-m','pip','freeze'],env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
results={}
for name,cmd in [('lint',['make','lint',f'PY={PY}']),('test',[PY,'-m','pytest','-q'])]:
 start=time.time()
 with (OUT/f'clean_env_{name}_retry.log').open('x') as f:
  f.write('COMMAND: '+shlex.join(cmd)+'\n');f.flush()
  p=subprocess.run(cmd,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
  f.write(f'\nR6_STEP2_{name.upper()}_RETURN_CODE={p.returncode}\n')
 results[name]={'command':cmd,'returncode':p.returncode,'elapsed_seconds':round(time.time()-start,3),'log':f'clean_env_{name}_retry.log'}
 (OUT/'clean_checks_retry_status.json').write_text(json.dumps(results,indent=2)+'\n')
 print(f'clean_{name}_retry: returncode={p.returncode}; elapsed_seconds={results[name]["elapsed_seconds"]}',flush=True)
print('clean_checks_retry_complete=True',flush=True)
