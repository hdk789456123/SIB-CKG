# R5授权账本补丁的持久化校验入口

运行：`python scripts/verify_r5_ledger_patch.py`。仅离线读取既有结果、重算校验统计，不生成答案，不执行评测，不写回batch2产物；所有socket构造均被拦截。

四份原临时快照逐字复制，SHA见snapshot_manifest.json；不再使用/tmp指针。before.json保存账本补丁前六份获准文件的字节、原36项保护SHA、4033个batch2文件SHA、额外数据SHA及audit文件大小/mtime与目录清单。审计树的历史保护只能核对当时已记录的大小/mtime与路径，不能冒称保存了其内容SHA；这些检查依赖本机冻结产物仍在，重新检出时文件mtime变化会使该历史保护失败。

原protected_inputs.json、原verify_r5_formal_results.py和所有batch2文件保持冻结。仅numbers.csv使用用户明确授权的新SHA；另35项原SHA仍逐项核对。1576条新增账本记录逐项绑定源文件和定位器，历史数字只迁移、不改值；原验收脚本通过runpy运行，其写回报告动作被抑制，统计值仍与已冻结报告逐项比较。

批次3获准更新的figure_types.csv不在原36项清单内，但在额外数据快照中。本入口显式校验其原表SHA、冻结新SHA及只改human_type/annotator/notes的100行，未对这项改动假称旧SHA未变。计划与HANDOFF只允许顶部三行状态变化，历史正文仍冻结。snapshot_manifest.json列明这两处对原临时校验脚本的适用范围调整。

输入/模型/账单/score_changes均不改；不替换历史验收事实，不代表R5质量认证。登记：AI辅助审核 + AI-R5-008。
