# 批次4离线执行入口

用户2026-12-18授权的批次4，仅此批次。运行入口：

- `HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 python scripts/eval_batch4_offline.py`
- `HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1 python scripts/review_shap_mechanism.py`
- `python scripts/verify_batch4_offline.py`

前两项只读取指定冻结数据，未使用付费接口、未重抽、未重建图、未调用旧R2/R5评测器或重跑旧test。coverage读取是本次获准的共同holdout清点，不改旧分数。

A的共同训练条件未成立：正则全体training_eligible=false、单位空、块绑定未证实。两组MAE/R²均null；不是零误差，也不能比较两份既有CV分数。合法退出结局为“排除并写理由”，科学前置缺口见OQ-R3B-001。616/524的两个总体口径分别含527/451条本次目标属性，比容量377/326，保持率150/125；其余属性不在本次模型目标内。

C的解释复核覆盖每任务27列。mean|SHAP|、加和与采样位置均由原值重算检查；没有重算归因或改模型。元数据实际seed=0，与用户背景写的20261212不同，保留原值并披露。判断中的“排除”仅排除科学机制解释，不修改输入列。两个已知伪信号是煅烧温度混入测试温度、相名和简写被解析为单元素组成。

batch4_guard.json保存执行前保护输入SHA及audit原路径/大小/mtime；不是新增审核包。全量audit内容SHA未保存，因此校验只能声称已记录的路径/大小/mtime不变。四份前置报告与候选文件只读，来源SHA见协议。新产物全部位于outputs/eval/r3b和outputs/eval/r4b；代码和必要单元测试位于scripts及tests。

本批固定quality_certified=false、exploratory=true；AI辅助审核登记AI-R3B-001/AI-R4B-001，不构成独立人工审核。停止在批次4，不进入批次5。
