"""Prepare gates, append-only metrics and documentation diffs from actual local logs."""
import csv,difflib,hashlib,io,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,v):(OUT/name).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
install=json.loads((OUT/'install_status.json').read_text());checks=json.loads((OUT/'clean_checks_status.json').read_text());repro=json.loads((OUT/'clean_env_reproduce_status.json').read_text());guard=json.loads((OUT/'step1_guard.json').read_text())
gates={'review_entry':'AI-R6-001','review_method':'AI辅助审核','date':'2026-12-18','scope':'batch6_step1_local_only','allowed_gate_statuses':['pass','fail','not_run'],'clean_environment_acceptance':'fail','quality_certified':False,'API_calls':0,'GPU':0,'cost_CNY':0,'vendor_invoice_CNY':'not_applicable_no_model_calls_in_this_step','historical_vendor_invoice_CNY':'unknown','step2_started':False,'gates':{
'conda_environment_creation':{'status':'pass','returncode':install['conda_create']['returncode'],'environment':install['environment'],'source_file':'clean_env_install.log'},
'clean_environment_installation':{'status':'fail','returncode':install['pip_install']['returncode'],'reason':'pypi.org connection timeout while installing build dependency setuptools>=72; no evidence of missing published version','source_file':'clean_env_install.log','open_question':'OQ-R6-001'},
'local_lint':{'status':'fail','returncode':checks['lint']['returncode'],'reason':'No module named ruff; lint checks not executed','source_file':'clean_env_lint.log'},
'local_pytest':{'status':'fail','returncode':checks['test']['returncode'],'reason':'No module named pytest; collection/tests not executed; no passed/skipped count','source_file':'clean_env_test.log'},
'local_reproduce':{'status':'fail','returncode':repro['returncode'],'preview':repro['preview'],'completed_stages':len(repro['stages']),'reason':repro['blocked_reason'],'source_file':'clean_env_reproduce.log','open_question':'OQ-R6-002'},
'remote_CI':{'status':'not_run','reason':'user reports 10.12.1.182 unreachable; remote execution deferred to step2'},
'document_consistency':{'status':'pass','source_file':'document_source_facts.json','diff_file':'docs_diff.md','reason':'README, DATA_CARD, PROMPT_CARD match frozen facts and actual targets; local failure disclosed; no remote pass claim'},
'v1.0-thesis_tag':{'status':'not_run','lifecycle':'not_created','reason':'not authorized in step1; remote CI and local acceptance not passed'},
'R7_data_preparation':{'status':'not_run','lifecycle':'not_started','reason':'deferred to step2; reproduce failed before stages'},
}}
save('quality_gates.json',gates)
# Only append new step-specific metrics. Preserve original bytes and row ordering.
p=ROOT/'outputs/thesis/numbers_detail.csv';before=p.read_bytes();assert sha(p)==guard['protected_sha256']['outputs/thesis/numbers_detail.csv']
fields=next(csv.reader(io.StringIO(before.decode('utf-8-sig'))));rows=[]
for key,value,unit in [('API_calls',0,'count'),('GPU',0,'count'),('cost_CNY',0,'CNY')]:
 rows.append({'metric':f'r6_step1_AI_R6_001_{key}_20261218','value':str(value),'unit':unit,'source_command':'/opt/anaconda3/bin/python outputs/eval/r6-20261218/run_clean_checks.py','source_file':'outputs/eval/r6-20261218/quality_gates.json','date':'2026-12-18','used_in':'R6 local environment gate','status':'local-step-only-installation-and-reproduce-failed'})
buf=io.StringIO(newline='');w=csv.DictWriter(buf,fieldnames=fields,lineterminator='\n');w.writerows(rows)
with p.open('ab') as f:f.write(buf.getvalue().encode())
save('ledger_provenance.json',{'review_entry':'AI-R6-001','before_sha256':hashlib.sha256(before).hexdigest(),'before_bytes':len(before),'before_rows':len(list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))))),'after_sha256':sha(p),'added_rows':len(rows),'historical_rows_changed':0,'numbers_csv_changed':False,'source_file':'outputs/eval/r6-20261218/quality_gates.json','source_sha256':sha(OUT/'quality_gates.json'),'rows':[dict(r,source_pointer='/'+k) for r,k in zip(rows,['API_calls','GPU','cost_CNY'])]})
print('r6_gates: clean_acceptance=fail; remote_CI=not_run; tag=not_created; R7=not_started; API_calls=0; GPU=0; cost_CNY=0')
print('ledger: detail_added=3; historical_rows_changed=0; numbers_csv_changed=0')
