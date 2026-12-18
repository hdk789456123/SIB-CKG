"""Record actual outcomes, append decisions/metrics, preserve every step1 file."""
import csv,difflib,hashlib,io,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218'
def load(n):return json.loads((OUT/n).read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,x):(OUT/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
g=load('step2_guard.json');i=load('clean_env_install_retry_status.json');c=load('clean_checks_retry_status.json');r=load('reproduce_isolated_status.json')
assert not (OUT/'quality_gates_step2.json').exists()
stats=next((s for s in reversed((OUT/'clean_env_test_retry.log').read_text().splitlines()) if ' passed' in s or ' failed' in s),'no terminal statistics')
clean=i['returncode']==0 and all(c[n]['returncode']==0 for n in ['lint','test']);repro=r['completed'] and not r['preview']
audit=r['R7_data_preparation']['lora_source_audit'].get('audit',{});r7=audit.get('technical_pass') is True and audit.get('errors_n')==0
q={'review_entry':'AI-R6-002','date':'2026-12-18','previous_gate_file':'quality_gates.json (AI-R6-001 unchanged)','clean_environment_acceptance':'pass' if clean else 'fail','reproduce_acceptance':'pass' if repro else 'fail','quality_certified':False,'API_calls':0,'GPU':0,'cost_CNY':0,'gates':{
'clean_environment_installation':{'status':'pass' if i['returncode']==0 else 'fail','returncode':i['returncode'],'attempts':len(i['attempts']),'elapsed_seconds':i['total_elapsed_seconds'],'source_file':'clean_env_install_retry.log'},
'local_lint':{'status':'pass' if c['lint']['returncode']==0 else 'fail',**c['lint']},
'local_pytest':{'status':'pass' if c['test']['returncode']==0 else 'fail','statistics':stats,**c['test']},
'local_reproduce':{'status':'pass' if repro else 'fail','returncode':r['returncode'],'preview':r['preview'],'completed_stages':r['completed_stages'],'stages_total':len(r['stages']),'clone':r['clone'],'source_file':'reproduce_isolated_status.json'},
'remote_CI':{'status':'not_run','reason':'requires subsequent user confirmation; no push or remote CI this step'},
'v1.0-thesis_tag':{'status':'not_run','lifecycle':'not_created','reason':'remote CI not passed; tag not authorized'},
'local_commit':{'status':'not_run','lifecycle':'eligible' if clean and repro else 'not_created','reason':'both local acceptance gates required; no commit on failed pytest'},
'R7_data_preparation':{'status':'pass' if r7 else 'fail' if r['R7_data_preparation']['lora_data']['exists'] else 'not_run','lifecycle':'prepared_candidate_only' if r7 else 'incomplete' if r['R7_data_preparation']['lora_data']['exists'] else 'not_started','source_audit_technical_pass':r7,'quality_certified':False,'training_authorized':False,'gpu_training':False,'source_counts':audit.get('counts',{}),'location':r['clone']+'/outputs/overnight/r6-clean-repro-20261218/lora_data'}}}
save('quality_gates_step2.json',q)
remaining=23;updates={}
if i['returncode']==0:
 a=f"\n处理结果追加（2026-12-18，AI-R6-002）：采纳。沿用sib-rag-clean-20261218、原包源、原约束与原命令 python -m pip install -e '.[dev,research]'，首次重试rc=0，耗时{i['total_elapsed_seconds']}秒；网络下载阻断在本次实测范围内解除，本条原失败日志保留不改。lint rc={c['lint']['returncode']}，pytest rc={c['test']['returncode']}，原始统计“{stats}”。安装恢复不等于全量测试通过；新发现的GraphML后端差异另见OQ-R6-003。依据：outputs/eval/r6-20261218/clean_env_install_retry.log、clean_env_versions_retry.txt、clean_checks_retry_status.json。\n"
 remaining-=1
else:
 a=f"\n处理结果追加（2026-12-18，AI-R6-002）：保留原值并写理由。本轮原命令/原源/原约束安装rc={i['returncode']}，仍未解除；原始错误见outputs/eval/r6-20261218/clean_env_install_retry.log，不改代码或依赖绕过。\n"
if repro:
 b=f"\n处理结果追加（2026-12-18，AI-R6-002）：采纳。用户授权APFS副本{r['clone']}，其中执行原make reproduce返回0、非preview、完成{r['completed_stages']}/{len(r['stages'])}阶段；原仓写入与全部网络被外部规则拒绝。冻结1934篇快照原字节保留（sha720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a），49个只读来源链接保留原始manifest绝对身份，APFS输入副本另存未丢弃，代码/评分未改。新图、latest、状态块、候选数据与来源审计、CPU属性模型和资产均留副本，只有日志/状态/摘要拷回本轮证据目录。来源审计technical_pass={r7}；R7仅候选准备，quality_certified=false、training_authorized=false、GPU=0。本条写入边界冲突按授权隔离方案解除，不授权原仓裸跑或训练；第一步失败证据不改。依据：outputs/eval/r6-20261218/reproduce_isolated_status.json、isolated_reproduce_logs/、clone_source_path_bindings.json、reproduce_isolated.sb。\n"
 remaining-=1
else:
 b=f"\n处理结果追加（2026-12-18，AI-R6-002）：保留原值并写理由。APFS副本原make reproduce rc={r['returncode']}，status={r['status']}，preview={r['preview']}，完成{r['completed_stages']}/{len(r['stages'])}阶段，未达复现验收；不改代码/数据绕过。详见outputs/eval/r6-20261218/reproduce_isolated_status.json及isolated_reproduce_logs/，第一步失败原证据不改。\n"
new_oq=''
if c['test']['returncode']!=0:
 new_oq="""\n\n## OQ-R6-003 — 声明依赖下GraphML标量CR往返不保真（AI-R6-002）

结论：保留原值并写理由。保留真实全量pytest失败，不修改生产代码、测试、依赖声明或临时补装未声明lxml来绕过；排除干净环境验收通过主张，按前置门不创建本地commit、不push、不运行CI、不打tag。
依据：outputs/eval/r6-20261218/clean_env_test_retry.log、graphml_failure_diagnostic.json、graphml_environment_comparison.json和graphml_failed_test_fixture/。全量失败仅tests/infrastructure/graph/test_kg_v2.py::test_graphml_replaces_xml_illegal_controls_but_preserves_raw_jsonl_and_non_bmp。节点JSON嵌套与非法控制符检查通过，标量边quote末尾预期codepoint[9,10,13]，读回[9,10,10]；即CR被标准XML读取归一为LF，非BMP保留。独立合成标量探针显示同为NetworkX3.6.1：clean环境无lxml，写原始CR后读回LF；旧环境含lxml6.1.3，写CR字符实体并保真。本次仅只读失败产物与合成探针，没有重跑pytest、安装lxml或修改旧环境。
处理：原JSONL原值未改，副本reproduce的退出码与阶段状态另行如实记录；即使返回0也不替代失败的引文保真门。安装和lint成功不代表完整clean gate通过。
需决策：另批授权将保真XML后端纳入声明依赖，或修复通用GraphML序列化路径；不得靠放宽测试、静默改变证据原文或冒称与旧环境一致。当前按授权边界停止，未选定修复方案。
"""
 remaining+=1
name='docs/thesis_planning/OPEN_QUESTIONS.md';p=ROOT/name;text=p.read_text();assert text==g['before_docs'][name]
anchor='\n## OQ-R6-002 —';assert text.count(anchor)==1
text=text.replace(anchor,a+anchor,1);text+=b+new_oq;p.write_text(text);updates[name]={'insertions':[a,b]+([new_oq] if new_oq else [])}
for name in ['docs/HANDOFF_CODEX.md','docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md']:
 p=ROOT/name;lines=p.read_text().splitlines(keepends=True);assert ''.join(lines)==g['before_docs'][name]
 lines[1:4]=['日期：2026-12-18\n','当前批次：6（第二步）（AI-R6-002 干净环境重试与独立副本复现；push/远端CI待确认）\n',f'剩余待决项数：{remaining}（按实测更新OQ；完成即停，未push/CI/tag）\n'];p.write_text(''.join(lines))
addition=f"""\n\n### 2026-12-18 R6第二步本机验收（AI-R6-002）

沿用独立环境 /opt/anaconda3/envs/sib-rag-clean-20261218，不换源、不降低依赖约束；安装rc={i['returncode']}，lint rc={c['lint']['returncode']}，pytest rc={c['test']['returncode']}，原始统计：{stats}。
APFS副本 {r['clone']} 内运行原make reproduce，rc={r['returncode']}，preview={r['preview']}，完成{r['completed_stages']}/{len(r['stages'])}阶段；未在原仓运行。固定快照仍读原仓绝对路径，49个只读输入链接保持冻结manifest身份；外部规则禁止回写原仓及复现联网。
当前质量门为 outputs/eval/r6-20261218/quality_gates_step2.json；第一步quality_gates.json、verification.*、delivery_manifest.json冻结不覆盖，第二步用_step2后缀。
GraphML标量引文CR往返的clean环境失败详见OQ-R6-003：声明依赖无lxml时读回LF；旧环境lxml6.1.3保留CR。此步未补装/改代码绕过，未达到全量测试门不提交。缓存复现退出0也不能替代该保真测试。
候选数据与CPU属性模型复现不是GPU/LoRA训练；训练仍未授权。push、远端CI与v1.0-thesis均未执行，需后续明确确认。
"""
name='README.md';p=ROOT/name;assert p.read_text()==g['before_docs'][name];p.write_text(p.read_text()+addition);updates[name]={'append_text':addition}
entry=f"""\n\n## AI-R6-002 — 干净环境安装重试与APFS独立副本复现（2026-12-18）

结论：采纳真实安装/隔离复现证据，保留测试失败并写理由，排除未达门的通过与质量认证主张。review_method=AI辅助审核，review_entry=AI-R6-002；不是人工标注。原生产代码/数据/评分/题库/图谱/.env不改，第一步所有文件冻结，新的同名验收文件统一_step2后缀。完成即停，push/远端CI/tag未执行。
安装：同一sib-rag-clean-20261218环境，原源、原约束、原pip install -e '.[dev,research]'命令；尝试{len(i['attempts'])}次，rc={i['returncode']}，耗时{i['total_elapsed_seconds']}秒。make lint rc={c['lint']['returncode']}，全量软件pytest rc={c['test']['returncode']}；原始统计“{stats}”。关键版本和完整freeze随日志保留，未修改旧sib-rag-py311环境。GraphML边标量CR往返失败、clean缺lxml与旧环境lxml6.1.3的合成探针对照另登记OQ-R6-003；不补装不改代码绕过，不重跑测试挑结果。
隔离：cp -cR创建{r['clone']}；其中原make reproduce使用原仓冻结1934篇快照sha720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a及新NIGHT_OUT。49个只读来源链接保留冻结source_manifest绝对身份，APFS输入副本另存；原editable安装未改，clone cwd/脚本PROJECT_ROOT/sys.path优先加载副本backend。生产代码逐字同SHA；外部规则拒绝写原仓、两侧audit及全部网络。新的图、状态块、LoRA候选/来源审计、4组CPU属性模型和资产全部留副本，仅拷回status、阶段日志和摘要。
实际复现rc={r['returncode']}、status={r['status']}、preview={r['preview']}、完成{r['completed_stages']}/{len(r['stages'])}阶段；来源审计technical_pass={r7}，计数={json.dumps(audit.get('counts',{}),ensure_ascii=False)}。R7只有候选准备/出处完整性核对，不是材料学认证或训练批准；quality_certified=false、training_authorized=false。模型API=0、GPU=0、模型费用=0；旧账单仍unknown，不将未知记0。R2/R5 test未重跑。
验收前置：仅安装/lint/pytest与reproduce全过才允许本地commit；否则不提交。现态详见quality_gates_step2.json；第一步失败保留。OQ-R6-001/002按本步证据追加处理，新缺口OQ-R6-003另记，待决{remaining}；HANDOFF/计划只改状态三行。numbers.csv不变，numbers_detail.csv仅追加本轮可回溯数字和0模型调用费用，来源SHA/指针见ledger_provenance_step2.json。
产物：outputs/eval/r6-20261218/的clean_env_install_retry.log、clean_env_versions_retry.txt、clean_env_freeze_retry.txt、clean_env_lint_retry.log、clean_env_test_retry.log、clone_creation_status.json、clone_source_path_bindings.json、reproduce_isolated.log、reproduce_isolated_status.json、isolated_reproduce_logs/、step2_guard.json、verify_r6_step2.py、verification_step2.*、delivery_manifest_step2.json。只读校验：/opt/anaconda3/bin/python outputs/eval/r6-20261218/verify_r6_step2.py。
"""
name='docs/thesis_planning/2026-12-15-ai-assisted-review-register.md';p=ROOT/name;assert p.read_text()==g['before_docs'][name];p.write_text(p.read_text()+entry);updates[name]={'append_text':entry};save('document_updates_step2.json',updates)
p=ROOT/'outputs/thesis/numbers_detail.csv';before=p.read_bytes();assert sha(p)==g['ledger_before_sha256'];fields=next(csv.reader(io.StringIO(before.decode('utf-8-sig'))))
metrics=[('API_calls',0,'count','quality_gates_step2.json','/API_calls'),('GPU',0,'count','quality_gates_step2.json','/GPU'),('cost_CNY',0,'CNY','quality_gates_step2.json','/cost_CNY'),('install_returncode',i['returncode'],'exit_code','clean_env_install_retry_status.json','/returncode'),('lint_returncode',c['lint']['returncode'],'exit_code','clean_checks_retry_status.json','/lint/returncode'),('pytest_returncode',c['test']['returncode'],'exit_code','clean_checks_retry_status.json','/test/returncode'),('reproduce_returncode',r['returncode'],'exit_code','reproduce_isolated_status.json','/returncode'),('reproduce_completed_stages',r['completed_stages'],'count','reproduce_isolated_status.json','/completed_stages')]
for key,value in audit.get('counts',{}).items():metrics.append(('r7_'+key,value,'count','reproduce_isolated_status.json','/R7_data_preparation/lora_source_audit/audit/counts/'+key))
rows=[];provenance=[]
for key,value,unit,source,pointer in metrics:
 row={'metric':'r6_step2_AI_R6_002_'+key+'_20261218','value':str(value),'unit':unit,'source_command':'make reproduce (APFS clone); make lint; python -m pytest -q (clean environment)','source_file':'outputs/eval/r6-20261218/'+source,'date':'2026-12-18','used_in':'R6 local environment and isolated replay gate','status':'local-only-remote-CI-not-run;quality_certified=false'}
 rows.append(row);provenance.append(dict(row,source_sha256=sha(OUT/source),source_pointer=pointer))
buf=io.StringIO(newline='');writer=csv.DictWriter(buf,fieldnames=fields,lineterminator='\n');writer.writerows(rows)
with p.open('ab') as f:f.write(buf.getvalue().encode())
save('ledger_provenance_step2.json',{'review_entry':'AI-R6-002','before_sha256':hashlib.sha256(before).hexdigest(),'before_bytes':len(before),'before_rows':len(list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))))),'after_sha256':sha(p),'added_rows':len(rows),'historical_rows_changed':0,'numbers_csv_changed':False,'rows':provenance})
diffs=[];counts={}
for name,before in g['before_docs'].items():
 lines=list(difflib.unified_diff(before.splitlines(keepends=True),(ROOT/name).read_text().splitlines(keepends=True),fromfile='before/'+name,tofile='after/'+name));diffs+=lines
 if lines:counts[name]={'added':sum(s.startswith('+') and not s.startswith('+++') for s in lines),'deleted':sum(s.startswith('-') and not s.startswith('---') for s in lines)}
(OUT/'docs_diff_step2.md').write_text('# AI-R6-002 文档差异（相对第二步开工快照）\n\n'+''.join(diffs));save('doc_change_counts_step2.json',counts)
print(f'step2_records: clean_acceptance={q["clean_environment_acceptance"]}; reproduce_acceptance={q["reproduce_acceptance"]}; remaining_OQ={remaining}; detail_added={len(rows)}; docs_changed={len(counts)}')
print('pytest_original_statistics: '+stats)
