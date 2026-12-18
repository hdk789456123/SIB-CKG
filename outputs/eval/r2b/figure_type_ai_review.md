# 图类型AI辅助审核结果（AI-R2B-001）

review_method=AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。
逐张查看100个image_path原图后冻结标签；本表为模型预测与AI参考标签的一致率，不是人工标注认证。
Wilson区间是固定分层样本的描述性区间，未校正同论文图像相关性。
准确率：88/100 = 0.8800；Wilson95% [0.8019, 0.9300]。
覆盖率：99/100 = 0.9900；present-only：88/99 = 0.8889。
缺预测按未命中计：F017。

| family | n | present | correct | accuracy | present-only | Wilson95% |
|---|---:|---:|---:|---:|---:|---|
| layered_oxide | 40 | 39 | 33 | 0.8250 | 0.8462 | [0.6805, 0.9125] |
| pba | 30 | 30 | 27 | 0.9000 | 0.9000 | [0.7438, 0.9654] |
| polyanion | 30 | 30 | 28 | 0.9333 | 0.9333 | [0.7868, 0.9815] |

按可见原始裁图；多面板取主要可见内容；电压容量曲线即使多倍率仍为gcd；差分容量、扩散系数、红外、能垒及单元素分布图归other；独立等效电路为schematic；无认证结论。

F001 prediction schema inspected before original viewing; other 99 predictions not inspected before freeze; not fully blinded

标签冻结后不依据预测修改；混合面板、other边界及单一AI判断带来参考偏差。
原表、标签及预测SHA与逐图结果保存在同名JSON和figure_types_freeze.json。
