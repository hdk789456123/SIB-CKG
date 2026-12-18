# 图注配对AI辅助审核（AI-R2B-002）

review_method=AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。

逐张查看image_path原图并与解析器caption对照。父图图注包含当前面板即正确，无需当前裁图同时包含父图全部面板；图注格式/OCR小错不单独算错配。图注仅描述其它面板、不同测量/体系/图号且未对应本图内容则错误；正文提及其它图不自动算对应。结论是AI辅助审核，不是独立人工标注；Wilson区间未校正同论文图像相关性。

逐张原图100/100；正确93/100=0.9300；Wilson95% [0.8625, 0.9657]；错误7。

|错误图|判据|
|---|---|
|F009|原图b为CV，所配正文仅讲图6e循环与6f倍率，未对应此CV面板。|
|F038|原图为XRD衍射峰，图注却描述SEM/TEM与EDS显微图。|
|F071|原图为Fe K-edge吸收谱，图注只描述Rietveld/加热XRD的a-f。|
|F079|原图为带原子图例的晶体示意，所配正文只述XRD峰及精修。|
|F095|原图为失重-温度TGA曲线，图注却描述第1至9圈dQ/dV。|
|F097|原图为Graphite全电池C/4、79Wh/kg；图注为Na2Ti3O7、C/1.5。|
|F098|原图为0.25M电解液循环衰减；所配图3正文主要描述8M CV/XPS。|

标签冻结后不依据任何模型预测修改；外部模型API=0；原始gold保持不动。

CSV保留原样本身份、caption、image_path及逐图理由，冻结SHA见同名JSON。
