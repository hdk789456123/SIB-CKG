"""Append disclosure and exact observed outcome; never modify evaluation traces."""
import json
from pathlib import Path

ROOT = Path.cwd()
OUT = ROOT / 'outputs/eval/r4/fix2-20261218'
report = json.loads((OUT / 'text2cypher_dev_execution.json').read_text())
assert report['executed_questions'] == 29 and report['stop_reason'] is None
assert not report['unrun_ids']
guard = json.loads((OUT / 'fix2_guard.json').read_text())
metrics, budget = report['metrics']['overall'], report['budget']
recovered = report['interpretation']['recovered']
pending = 20 if recovered else 21
usage = [json.loads(p.read_text()) for p in sorted((OUT / 'usage').glob('call-*.json'))]
totals = {k:sum(c[k] for c in usage) if all(type(c[k]) is int for c in usage) else None for k in ['input_tokens','output_tokens','total_tokens']}
totals.update(API_requests=len(usage), unknown_usage_calls=budget['unknown_usage_calls'], vendor_invoice_CNY=None)
(OUT / 'usage_totals.json').write_text(json.dumps(totals,ensure_ascii=False,indent=2)+'\n')
register = 'docs/thesis_planning/2026-12-15-ai-assisted-review-register.md'
p = ROOT / register
assert p.read_text() == guard['prior_docs'][register]
interpretation = ('采纳C1恢复后的dev指标：达到预注册ok≥15/29且correct≥8/26阈值，结果支持提示词/重试组合改动与下降相关；保留全部失败，排除独立因果和泛化认证主张。'
                  if recovered else '保留本轮原值并写理由：未达到预注册ok≥15/29且correct≥8/26阈值；排除“已恢复/已证明下降根因”的主张，证据缺口登记OQ-R4-002。')
text = f'''\n\n## AI-R4-003 — C1提示词/重试恢复的单轮dev29对照（2026-12-18）

授权与预注册：只做用户指定C1，一次真实dev29，完成即停、不进入批次6。SYSTEM_PROMPT与AI-R4-001逐字同哈希339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28；恢复2条few-shot、ontology原schema及call_json默认max_retries=2/默认反馈。保留AI-R4-002 invalid_output契约、显式null、来源限定gold公式评分、graph_tool降级与UsagePersistenceError重抛。未改mentions图数据/别名、冻结题库、rubric或gold。

方法：只读Neo4j 127.0.0.1:7687 v2.4、生产chat_primary=qwen4-max；每题至多2次逻辑attempt，一次call_json计1次，内部JSON重试不增加attempts。原生DB/guard修复及transport重试可能使单题超过3个API请求，因此按用户给定87设本轮总请求硬门；逐请求记录真实usage与延迟。冻结在首次API前写入，结果出现后未改prompt、不重跑、不择优、无模板回退。review_method=AI辅助审核，review_entry=AI-R4-003；不是人工标注或盲测。

结果：ok={metrics['ok']}/29，correct={metrics['correct']}/{metrics['correctness_denominator']}；状态分布{json.dumps(metrics['status_counts'],ensure_ascii=False,separators=(',',':'))}；API={len(usage)}；input/output/total={totals['input_tokens']}/{totals['output_tokens']}/{totals['total_tokens']}；未知用量={budget['unknown_usage_calls']}；公开价估计¥{budget['known_public_rate_subtotal_CNY']:.7f}；vendor_invoice_CNY=unknown。历史750为规划预留，前两轮R4估计1.68946+1.64760另计；本轮结束全局规划¥{budget['global_planning_total_CNY']:.7f}，R4合计¥{budget['combined_R4_planning_CNY']:.7f}，均非账单认证。

判读：{interpretation}AI-R4-001为ok18/29、原口径10/26、新口径11/26；AI-R4-002为ok7/29、correct3/26，三轮逐题29行比较保留。单轮同时恢复prompt和重试，无法分别识别两者影响，也无法排除模型随机性；同一dev已用于提示词开发。机理3题排除正确率分母；quality_certified=false、plan_acceptance_claimed=false。mentions数组提示本轮不加回，后续修改须另行授权。

输出：outputs/eval/r4/fix2-20261218/内fix2_guard.json、text2cypher_execution_freeze.json、SYSTEM_PROMPT.txt、questions/、usage/、budget_live.json、usage_totals.json、text2cypher_dev_execution.{{json,md}}、comparison_with_AI-R4-001_and_002.csv、execution.log、verification.{{json,log}}、make_test.log、ruff.log、project_ruff.log、ledger_provenance.json。运行：/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_fix2.py（仅本轮一次，已封存，不可重跑）；只读复核：/opt/anaconda3/envs/sib-rag-py311/bin/python outputs/eval/r4/fix2-20261218/verify_fix2.py。numbers_detail.csv仅追加本轮指标，numbers.csv不改。

旧证据：outputs/eval/r4/原文件与fix-20261218/全部保持原SHA；旧batch5及AI-R4-002 verifier对本轮授权修改的组件/测试出现SHA不一致属于预期，fix2_guard记录改前/改后及理由，未修旧verifier或快照。软件测试使用py311；原始统计见make_test.log，Ruff两日志保留。本轮不运行benchmark test/R5，audit只读，.env不改。
'''
p.write_text(p.read_text()+text)
oq_name = 'docs/thesis_planning/OPEN_QUESTIONS.md'
p=ROOT/oq_name
assert p.read_text()==guard['prior_docs'][oq_name]
if not recovered:
    assert '## OQ-R4-002' not in p.read_text()
    p.write_text(p.read_text()+f'''\n\n## OQ-R4-002 — C1未恢复后的提示词/重试、契约层与模型随机性证据缺口（AI-R4-003）

结论：保留原值并写理由。用户预注册C1恢复AI-R4-001提示词及默认重试，保留AI-R4-002契约和评分；单轮dev29实际ok={metrics['ok']}/29、correct={metrics['correct']}/26，未同时达到ok≥15与correct≥8。全部失败与状态原样留存，不重跑、不追加prompt改动；排除“已恢复”和“已证明根因”的主张。

证据边界：prompt已与001同SHA，call_json默认JSON重试恢复；契约层仍将非法输出归为invalid_output。本轮同时改变提示词和重试，且仅一次开发集执行；无法区分提示词/重试改动、契约层及模型随机性各自影响。不能据此把某一个因素确定为下降根因。

依据：outputs/eval/r4/fix2-20261218/text2cypher_execution_freeze.json、text2cypher_dev_execution.json、comparison_with_AI-R4-001_and_002.csv、questions/、usage/；旧001/002原证据只读保留。审核方式=AI辅助审核，登记编号AI-R4-003，quality_certified=false、plan_acceptance_claimed=false。

需要用户决策：后续是否授权新的独立诊断设计；本轮不开展、不等待、不进入批次6。剩余待决项数20→21。
''')
for name in ['docs/HANDOFF_CODEX.md','docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md']:
    p=ROOT/name
    assert p.read_text()==guard['prior_docs'][name]
    lines=p.read_text().splitlines(keepends=True)
    lines[1]='日期：2026-12-18\n'
    lines[2]='当前批次：5（修复二）（AI-R4-003 C1单轮dev29；保留预注册判读，完成即停）\n'
    lines[3]=f'剩余待决项数：{pending}（'+('达到C1恢复阈值；不代表质量认证，不进入批次6' if recovered else '新增OQ-R4-002；未达恢复阈值，不重跑、不进入批次6')+'）\n'
    p.write_text(''.join(lines))
print(f'fix2_documents: register=AI-R4-003; recovered={str(recovered).lower()}; pending={pending}; new_OQ={0 if recovered else 1}; status_lines_changed=6; historical_status_text_changes=0')
