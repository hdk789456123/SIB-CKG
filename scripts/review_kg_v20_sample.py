"""Replay the 200 explicit AI-assisted decisions, never draw a new sample.

AI-R5-005. Each decision was made by reading the fixed row, exact support edge and
original parsed source fragment. A 0 includes insufficient/mismatched support under
this strict rule; it is not a claim that a different experiment is impossible.
No API is used, and no graph value is edited by this review.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = '''
1|1|倍率序列中第五项106.26对应5C
2|1|CCT首圈136.56及10mA/g窗口相符
3|0|引文为P2/P3@MgO，行材料仅P2
4|1|NZM-W百圈81.7%，上下文上限4.4V
5|1|LCNFMT末项102.1对应5C
6|1|MLS电解液下千圈保持率82.8%
7|1|CFNM原文明示135.0及0.2C
8|0|80%为NFM@NH全电池ICE，器件身份丢失
9|0|98.3为ZSNFM全电池，行未区分半全电池
10|1|MEM-HCF百圈段明确200圈85%
11|1|QS-FNIBs在0.5C五百圈99.7
12|1|原文同名样品0.3C对应133
13|1|新鲜NM在10C的倍率相对保持率77.12%
14|1|2至4.1V序列末端5C对应99.5
15|1|固态电池1C百圈45.7，非液态42.5
16|1|NMA@AlOx温度序列第三项157
17|0|91.4属于NFM@CTA-4而非未改性NFM
18|0|八容量仅七倍率，0.2C配对不能认证
19|0|93属于bm-NVPox，行未区分研磨样品
20|0|62.7%是阴离子氧化还原可逆性
21|1|原文及对比表均给涂层样品百圈77.5%
22|1|空气暴露NFM在2C两百圈降至26
23|1|上限4.5V对应百圈62.5%
24|0|倍率末端OCR为sC，不能据此认证5C
25|1|NaMO首圈93，C/5对应0.2C
26|1|NFMC15首项序列136.66，循环段1C
27|1|NNLCMTMO在2C三百圈80.7
28|0|123仅归多金属PBA系列，具体配方不明
29|1|EC/DMC条件下NFM首圈104.6
30|1|原表O3-NM扩散系数列1.47e-15
31|1|80T/20L首圈120及0.1A/g相符
32|0|87%属calcination，行未区分两工艺
33|1|NLNMMO-0.1在5C两百圈74.45%
34|1|NM五十圈容量64.3对应保持率41.7%
35|1|LNM在0.05C放电162.7
36|1|原文第三倍率100mA/g对应140
37|1|HEO-0.04全电池0.1C初始117
38|0|NFMZ2原式Mn1/3-x，行误写Mn0.99
39|1|NM在20C相对倍率保持率59.5%
40|0|材料式缺Na/Ni/Fe且Y比例不匹配NFMY2
41|1|原文明示1C八百圈84.5%及2至4V
42|1|MTS25的ICE为第二项77.9%
43|1|原文0.1C下NFM容量159
44|1|NANMFO百圈保持率86.5%
45|1|同段三十圈剩余114.6，保持率58.9%
46|1|复相材料0.2C百圈保持率81.5%
47|1|Na0.76在2C对应第五容量114.4
48|1|NFCNMTL原文明示15C容量86
49|1|NFM在2至4.3V两百圈49.1%
50|1|P3-NNMVO在26mA/g容量约140.95
51|1|NaNFCMTC-1在2C对应110.8
52|1|100mA/g二十五圈从150降至80
53|1|NFCLBM五十圈容量161.8
54|1|NMO在10C为50.3，非改性NMMO
55|0|97.1%为赝电容贡献占比，非容量保持率
56|0|原文20mA/g，行放大成20000mA/g
57|0|99.2%为千圈循环CE，非首次CE
58|0|52.44为FeLS子反应贡献，非电极总容量
59|1|原文组分与0.1C容量131.9相符
60|0|113.4属8h的NVP/C，行混并工艺样品
61|1|原表y=0.7初始放电容量144
62|1|1.5至4.2V下5C相对0.1C为43.4%
63|1|未掺杂NCMA0首放121.9及0.1C相符
64|1|NCMOF全电池在2C对应74.1
65|0|94%属CNT复合NCFM10，行未区分添加剂
66|1|NCFMA-2充电平均扩散系数2.56e-9
67|0|6.56e-9属NNFM-T5，非原始NNFM
68|1|20C对照NFM为30.1
69|1|NLNMO@NbB放电131.27，原文对应
70|0|103.1属NVOPF@CNTs，行丢失CNT复合身份
71|1|六倍率第四项2C对应NFM容量101
72|0|原文ICE超过100%，行擅自截成100
73|1|MF在0.5C的序列项为111.6
74|0|478.3为FMT全电池能量，行仅材料主体
75|1|原文明示单相P2组容量约155
76|1|原文配方及1C九百圈70%相符
77|1|Na0.6材料C/10容量209及窗口相符
78|1|exp-NFM在1C两百圈54.7%
79|0|106.8属p-NVFP，行未区分碳支化样品
80|1|原文倍率性能段NNMC6高倍率容量89.7
81|1|MNC-3两百圈99.67，电流260mA/g
82|0|39.7为NFMCM全电池容量，器件身份丢失
83|0|原文decay与保留量表述冲突，不认证保持率
84|0|六倍率仅五容量，0.2C配对不能认证
85|1|NNMO-LiNb在0.1C首放157.4
86|1|NNMT序列首项0.1C容量191.3
87|1|NLC9MO首放194.9，非对照207.3
88|0|100%属NMF//NTP软包器件，行仅NMF
89|1|NMF-Y01全电池1C初始137.09
90|1|HEO在5C两百圈保持率76.8%
91|0|This work是文献指代，不能作为材料实体
92|1|NMO在5C容量33.80，区别于三改性样品
93|1|10C即2A/g千圈保持率85.14%
94|0|123属NVPF@V2O5-x，行丢失复合身份
95|0|96%是第一百圈CE，非首次CE
96|1|Fe-PB倍率序列第二项容量114.7
97|1|Sb-FCNMT在0.3C对应111.2
98|0|五倍率倍数仅四保持率且材料C修饰丢失
99|1|摘要与正文均明示5C容量72.1
100|1|ZnFeHCF-2在150mA/g两千圈58.5%
101|1|NM在1C初始109.84，序列对应
102|1|HEO-K10五百圈70.9，序列对应
103|1|V改性序列末项126.5对应NFMV-1.5
104|1|GITT给主体材料扩散系数约1e-12
105|1|LFANMT能量密度为第二项598.2
106|0|74.7%属O3@NaMM-1，行仅O3
107|0|90属F-NMVP@C纤维复合，非裸主体
108|0|NaLi(MgCuNiFeMn)O2省略配比，身份不足
109|1|NMCMO-0.12放电扩散系数3.62e-11
110|0|99%为库仑效率，非容量保持率
111|0|130为水系全电池能量，行仅NMVP主体
112|1|原文NFM对照10C末端容量1.2
113|1|全电池低温相对30°C容量保持71.5%
114|1|C/1.8五百圈44%，窗口4.3至2V
115|1|G2电解液中5A/g对应96.8
116|1|LCNFMT在1C三百圈71.5%
117|1|VC/C-G在0.2C容量176，原文明示
118|1|Na3VP对照全电池能量密度159.4
119|1|NMMC-0.10平均扩散系数6.14e-9
120|1|LCM3-P2/O3-32在10C容量83.6
121|1|溶液法Na1.73FeHCF初始104.8
122|1|摘要优化阴极10C容量90.0
123|1|NVMNP@C在100mA/g两百圈94.9%
124|1|NMNMM四倍率第二项0.5C对应96
125|0|128.4属NFMZT全电池，器件身份丢失
126|1|C3L5在1C百圈保持率86.1%
127|0|原文七容量对只列六倍率，配对不完整
128|1|Scheme-I首圈NFM188.3及0.1C相符
129|0|86.8%属P2/P3-NZMO，行仅P2
130|1|原文完整序列8%B首容量100.8
131|1|NFMO-Sc首圈123.5及0.1C窗口相符
132|1|MAOF恢复0.1C容量163.1
133|0|117.94属PC-NCM，行混并SC/PC工艺
134|1|NNMCL在1C两百圈容量101.6
135|0|72.8属NMFA/HC全电池，器件身份丢失
136|1|SA0.67百圈GITT扩散系数1.01e-10
137|1|CC-NCM在0.5C百圈41.8%及窗口相符
138|1|LNFMT全电池1C容量130.6
139|1|原文最优P2/O3配方容量221.8
140|1|Nb0.5@NFM首放181.1及0.1C相符
141|1|VFPB1在50mA/g稳定容量约70
142|1|HE-0.015全电池序列包含110.2
143|1|NZCM氧化峰拟合扩散系数1.57e-14
144|1|NNMM在1C首容量94.4，序列对应
145|1|NCMF0.05在1C两百圈剩82.1
146|1|原文可逆嵌钠0.38当量对应28
147|1|NFM三百圈保持率32.7%
148|1|未掺杂NFM初始156，区别于La样品
149|1|NVPF全电池室温初始容量115.9
150|0|Al0.016不是完整材料，容量属Mn-Fe-HEO
151|1|NaNM在0.1C首圈容量153.97
152|1|NMF未掺杂对照0.2C首圈130.1
153|0|六容量仅列七倍率，不能认证一一对应
154|1|空气暴露NZFMT在0.1C容量147.7
155|1|低温100mA/g四十圈容量82.5
156|1|NMO3倍率段明确124.64及1C
157|1|原表NFMCu0.2扩散系数5.1e-16
158|1|原文总结740°C样品三十圈75.05
159|1|NMFA0.01两百圈扩散系数4.77e-15
160|1|NM在0.2C初始容量94.1
161|0|90.6%属MgO包覆改性样品，行丢失包覆身份
162|0|2.62为AlLa/HC全电池电压，非阴极半电池
163|0|80.3%属NFM(OV)+MnFe2O4，非原始NFM
164|1|原文第三十圈放电容量161
165|1|FCM在0.1C序列首容量194.15
166|1|原表与正文均给NM扩散系数1.24e-12
167|0|83.58%属NFM-VD电解液样品，行未区分
168|1|NFM@B在1C两百圈87.7%
169|0|163为首次充电容量，合同仅收放电容量
170|0|110属NFM-10工艺样品，行未保留编号
171|0|100.5属O-NNMF，行混并C/O工艺
172|1|NFNCCMT-B0.02阴极活性质量能量384
173|1|FCC221在2C序列第五容量88.7
174|1|高熵配方5C四百圈保持率90.7%
175|1|NC0.05MMZ0.04在1C两百圈75.4
176|1|γ0.25百圈95%，与同组原文对应
177|1|FL-NFM-T首次CE为93.3%
178|1|NaCuZrFNM在0.5C序列第二项125.4
179|1|原文10C两千圈保持率85%
180|1|原文宽窗口放电167及10mA/g相符
181|1|原文配方在1C百圈保持率94%
182|1|高熵氧氟化物在0.3C放电126
183|1|单层3DP全电池1C一百五十圈81.3%
184|0|96%属DES-NFM，行混并SG与DES工艺
185|1|原文共掺杂样品能量密度479.4
186|1|F5-NM55在10C相对0.1C保持78%
187|1|NMT2在1C两百圈容量87.6
188|1|原文C/10平均放电容量180
189|1|NFMMg5原文起始0.05C容量171
190|1|calcination样品0.1C序列容量89
191|1|15h真空干燥样品原文容量139.5
192|1|NaNM五百圈仅剩初始11.84%
193|1|NFM在10C序列末容量97.7
194|1|NaFM在3C两百圈保持率64.7%
195|1|CFM-750扩散系数序列为2.97e-13
196|0|材料名化学式残缺，不能唯一认证样品
197|1|HEO对照0.1C初始127.4及窗口相符
198|1|LMNMT在负20°C及1C百圈容量57
199|1|正文明确NMNLZN在0.1C及窗口容量144
200|1|NVPFM-0.04在10C千圈保持87%
'''


def main():
    directory = ROOT / 'outputs/kg_quality/v2.0'
    sample = directory / 'sample.csv'
    raw = sample.read_bytes()
    rows = list(csv.DictReader(raw.decode('utf-8-sig').splitlines()))
    contexts = [json.loads(line) for line in (directory / 'review_context.jsonl').read_text().splitlines()]
    assert len(rows) == len(contexts) == 200 and all(not row['correct'] for row in rows)
    decisions = [line.split('|', 2) for line in DECISIONS.strip().splitlines()]
    assert [int(d[0]) for d in decisions] == list(range(1, 201))
    details = []
    for row, context, (_, correct, reason) in zip(rows, contexts, decisions, strict=True):
        assert row == context['original'] and len(reason) <= 40 and correct in {'0', '1'}
        support = context['supports'][0]
        locations = ([support['source_location']] if support['source_location'] else
                     support.get('partial_source_locations') or support.get('numeric_source_candidates', []))
        assert locations, f"no original source context for row {context['row']}"
        row.update(correct=correct, note=reason, review_method='AI辅助审核', review_entry='AI-R5-005',
                   evidence_id=support['evidence']['_key'],
                   disposition='采纳' if correct == '1' else '排除并写理由')
        details.append({'row': context['row'], 'measurement_id': row['measurement_id'],
                        'correct': int(correct), 'reason': reason, 'review_method': 'AI辅助审核',
                        'review_entry': 'AI-R5-005', 'disposition': row['disposition'],
                        'evidence_id': row['evidence_id'], 'source_locations': locations,
                        'support_quote': support['edge'].get('quote'),
                        'original_row_sha256': hashlib.sha256(json.dumps(context['original'], sort_keys=True).encode()).hexdigest()})
    (directory / 'sample_before_review.sha256').write_text(hashlib.sha256(raw).hexdigest() + '\n')
    with sample.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (directory / 'decisions.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in details))
    print(f"reviewed={len(rows)}/200; correct={sum(r['correct']=='1' for r in rows)}; method=AI辅助审核; entry=AI-R5-005; API=0")


if __name__ == '__main__':
    main()
