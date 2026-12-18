# R4b时间留出与三个案例（AI-R4B-001）

quality_certified=false；recommendation_ready=false；推荐入口未改、未调用。
固定cutoff=2023，仅year<2023的证据允许进候选和基线；2023至2026论文作留出，未知/2027年份不进入任一证据侧。
图内论文按时间：{'before_cutoff': 280, 'heldout': 1552, 'unknown_or_future': 69}；未认证留出签名14560，基体尚未成立，不能当有效分母。
有效候选0、明确对照0、有效留出目标0：Hit@3=0/0（未定义），Hit@5=0/0（未定义），不能写0%。OQ-R4B-001记录科学前置缺口。

## layered_oxide_high_voltage / P0141 (2024)

高压窗口2.0–4.5V、500圈保持率；Li/Cu/Ti协同改性没有单元素因果归因；关联边/引文仅供定位，不认证改性或基体。
早于cutoff同族观察2159条，仅为未认证库存；排序未运行。
六条件同值的早期未认证示例：[]；明确早期基线=[]。
留出论文候选测量（不进入早期排序）：
- Measurement:6f03517c42e10953：LCT-667 / 79.21 %；条件{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': 2.0, 'voltage_high_V': 4.5, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P0141:590551394500580e', 'quote': 'with a capacity retention rate of up to 79.21%', 'chunk_id': '590551394500580e'}]
同论文原文比较项（不是认证baseline）：
- NNMO / 45.07 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': 2.0, 'voltage_high_V': 4.5, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P0141:590551394500580e', 'quote': 'with a capacity retention rate of 45.07%', 'chunk_id': '590551394500580e'}]
- NNMO / 45.07 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': 2.0, 'voltage_high_V': 4.5, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P0141:590551394500580e', 'quote': 'with a capacity retention rate of 45.07%', 'chunk_id': '590551394500580e'}]
- NNMO / 45.07 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': 2.0, 'voltage_high_V': 4.5, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P0141:590551394500580e', 'quote': 'with a capacity retention rate of 45.07%', 'chunk_id': '590551394500580e'}]
- NNMO / 45.07 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': 2.0, 'voltage_high_V': 4.5, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P0141:590551394500580e', 'quote': 'with a capacity retention rate of 45.07%', 'chunk_id': '590551394500580e'}]
- NNMO / 45.07 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': 2.0, 'voltage_high_V': 4.5, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P0141:590551394500580e', 'quote': 'with a capacity retention rate of 45.07%', 'chunk_id': '590551394500580e'}]
正式候选证据=[]；正式基线证据=[]；ranking=[]；保留源值、排除推荐认证。

## nvp_rate / P069 (2024)

100C初始87.2与10000圈后63必须区分；N/S碳界面并非可直接等同晶格掺杂；关联边/引文仅供定位，不认证改性或基体。
早于cutoff同族观察775条，仅为未认证库存；排序未运行。
六条件同值的早期未认证示例：[]；明确早期基线=[]。
留出论文候选测量（不进入早期排序）：
- Measurement:14f6968b53d2ac22：NVP/NSC-75 / 87.2 mAh/g；条件{'current_density_mA_g': None, 'c_rate': 100.0, 'voltage_low_V': None, 'voltage_high_V': None, 'cycle_number': 1, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P069:827fabf42dd4f061', 'quote': 'Even at a very high current density of 100C, an initial speciﬁc discharge capacity of 87.2 mAh/g ... are exhibited by NVP/ NSC-75.', 'chunk_id': '827fabf42dd4f061'}]
同论文原文比较项（不是认证baseline）：
正式候选证据=[]；正式基线证据=[]；ranking=[]；保留源值、排除推荐认证。

## pba_cycling / P083 (2023)

25摄氏度5C500圈条件与高温保持率分开；实测式、缺陷和含水量也是混杂因素；关联边/引文仅供定位，不认证改性或基体。
早于cutoff同族观察206条，仅为未认证库存；排序未运行。
六条件同值的早期未认证示例：[]；明确早期基线=[]。
留出论文候选测量（不进入早期排序）：
- Measurement:10d240630aeda402：Co0.7Ni0.3HCF / 80.0 %；条件{'current_density_mA_g': None, 'c_rate': None, 'voltage_low_V': None, 'voltage_high_V': None, 'cycle_number': 500, 'temperature_C': None}；证据[{'evidence_id': 'Evidence:P083:9c7abbe3cf233175', 'quote': 'achieves high capacity retention of more than 80% after 500 cycles at room temperature', 'chunk_id': '9c7abbe3cf233175'}]
- Measurement:4f309b5d58100c7d：Co0.7Ni0.3HCF / 80.9 %；条件{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': None, 'voltage_high_V': None, 'cycle_number': 500, 'temperature_C': 25.0}；证据[{'evidence_id': 'Evidence:P083:6b93a98d480cdaf5', 'quote': 'excellent cycling stability with 80.9% capacity retention after 500 cycles at 5 C', 'chunk_id': '6b93a98d480cdaf5'}]
同论文原文比较项（不是认证baseline）：
- CoHCF / 57.2 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': None, 'voltage_high_V': None, 'cycle_number': 500, 'temperature_C': 25.0}；证据[{'evidence_id': 'Evidence:P083:ef4f68de9aa407f0', 'quote': 'a lower capacity retention of 57.2% under similar charge and discharge conditions.', 'chunk_id': 'ef4f68de9aa407f0'}]
- CoHCF / 57.2 %；{'current_density_mA_g': None, 'c_rate': 5.0, 'voltage_low_V': None, 'voltage_high_V': None, 'cycle_number': 500, 'temperature_C': 25.0}；证据[{'evidence_id': 'Evidence:P083:ef4f68de9aa407f0', 'quote': 'a lower capacity retention of 57.2% under similar charge and discharge conditions.', 'chunk_id': 'ef4f68de9aa407f0'}]
正式候选证据=[]；正式基线证据=[]；ranking=[]；保留源值、排除推荐认证。
