# 金标准高风险行复核清单

> 由 `scripts/flag_gold_rows.py` 生成。标记含义见脚本 docstring；
> 未被标记的行是“正文直接写明的数值”，按规范不需要逐条复核。
> 总计 568 行，其中 128 行带标记。

## P0131（4 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 5 | NNFM-CaTi | capacity_retention | 80.89 | inherited | NNFM-CaTi and NNFM-Ca maintain 80.89% and 75.75% of their initial discharge capa |
| 6 | NNFM-Ca | capacity_retention | 75.75 | inherited | NNFM-CaTi and NNFM-Ca maintain 80.89% and 75.75% of their initial discharge capa |
| 13 | NNFM-CaTi | specific_capacity | 120.7 | inherited | retaining a discharge capacity of 120.70 mAh/g after 200 cycles, corresponding t |
| 36 | NNFM-CaTi||HC pouch | energy_density | 145 | approx | achieving a high energy density of nearly 145 Wh/kg based on the whole weight |

## P0141（1 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 24 | LCT-667 | specific_capacity | 98.31 | inherited | LCT-667 still has a reversible capacity of 98.31 mAh/g and a capacity retention  |

## P0147（5 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 6 | NFM | capacity_retention | 62.59 | conflict | Pristine NFM exhibits an initial capacity of 126.25 mAh/g , which declines rapid |
| 8 | NFM@CLP2 | capacity_retention | 72.36 | conflict | the CLP-coated samples demonstrate enhanced cyclic stability, with retentions of |
| 15 | NFM@CLP1 | capacity_retention | 58.99 | conflict | the capacity retention of NFM@CLP1 (58.99%), NFM@CLP2 (61.80%), and NFM@CLP3 (63 |
| 16 | NFM@CLP2 | capacity_retention | 61.80 | conflict | the capacity retention of NFM@CLP1 (58.99%), NFM@CLP2 (61.80%), and NFM@CLP3 (63 |
| 17 | NFM@CLP3 | capacity_retention | 63.84 | conflict | the capacity retention of NFM@CLP1 (58.99%), NFM@CLP2 (61.80%), and NFM@CLP3 (63 |

## P0162（7 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 3 | P2-NaNMT | specific_capacity | 138.3 | computed | In contrast, the capacity of P2-NaNMT and O3-NaNMT decayed rapidly, from 138.3 d |
| 4 | P2-NaNMT | specific_capacity | 135.9 | computed | In contrast, the capacity of P2-NaNMT and O3-NaNMT decayed rapidly, from 138.3 d |
| 5 | O3-NaNFM | specific_capacity | 172 | computed | In contrast, the capacity of P2-NaNMT and O3-NaNMT decayed rapidly, from 138.3 d |
| 6 | O3-NaNFM | specific_capacity | 163.4 | computed | In contrast, the capacity of P2-NaNMT and O3-NaNMT decayed rapidly, from 138.3 d |
| 8 | Com-NaNMT | energy_density | 514 | approx | Based on the average output voltage of 3.57 V, the energy density of the Com-NaN |
| 27 | Com-NaNMT||HC full cell | specific_capacity | 220 | approx | It could deliver a reversible capacity of \~220 mAh/g at 0.5 C with a high avera |
| 28 | Com-NaNMT||HC full cell | average_voltage | 3.6 | approx | It could deliver a reversible capacity of \~220 mAh/g at 0.5 C with a high avera |

## P0171（3 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | NMTSb0.03 | specific_capacity | 147.8 | conflict | it delivers initial average reversible capacities of 147.8 mAh/g |
| 3 | NMT | specific_capacity | 117.3 | conflict | while NMT, NMTSb , NMTSb shows 117.3, 120.3, and 110.1 mAh/g , respectively |
| 6 | NMTSb0.03 | specific_capacity | 90 | conflict | The reversible discharge capacities of NMTSb<sub>0.03</sub> can achieve 90mAhg-1 |

## P0180（1 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 7 | P2-MNI2 | diffusion_coefficient | 1e-9 | approx | The DNa+ value is determined to be approximately 1e-9 via GITT |

## P0204（5 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 4 | NCMT | average_voltage | 3.44 | conflict | In the case of NCMT, it displays a smoother curve, higher average voltage (3.44  |
| 5 | NCMT | initial_coulombic_efficiency | 94.0 | conflict | In the case of NCMT, it displays a smoother curve, higher average voltage (3.44  |
| 14 | NCMT | specific_capacity | 47.3 | conflict | The rate performance also shows a significant improvement, achieving a discharge |
| 15 | NM | specific_capacity | 3.4 | conflict | The rate performance also shows a significant improvement, achieving a discharge |
| 19 | NM | capacity_retention | 47.3 | conflict | the NCMT exhibits outstanding cycling performance, retaining 75.7% of its capaci |

## P0209（1 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 18 | NFMLZ | specific_capacity | 100.4 | conflict | At 10 C, NFMLZ delivers 100.4 mAh/g , outperforming NFM (78.5 mAh~g-1) , NFML (9 |

## P0217（7 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | NLCR-Ar | capacity_retention | 62 | inherited | at a charging current density of 5 C, NLCR-Ar demonstrated a noticeable decline  |
| 3 | NLCR-Air | capacity_retention | 80.8 | inherited | at a charging current density of 5 C, NLCR-Ar demonstrated a noticeable decline  |
| 4 | NLCR-Ar | capacity_retention | 75.2 | inherited | When the current density went to 10C, NLCR-Ar displayed a capacity retention of  |
| 5 | NLCR-Air | capacity_retention | 89.1 | inherited | When the current density went to 10C, NLCR-Ar displayed a capacity retention of  |
| 6 | NLCR-Ar and NLCR-Air | specific_capacity | 110 | approx | For 20 C tests, both NLCR-Ar and NLCR-Air showed ≈110 mAh/g capacity |
| 7 | NLCR-Ar | capacity_retention | 66.3 | inherited | At the current density of 20 C, the NLCR-Air sample showed 87.7% capacity retent |
| 8 | NLCR-Air | capacity_retention | 87.7 | inherited | At the current density of 20 C, the NLCR-Air sample showed 87.7% capacity retent |

## P0221（6 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | PNHEOF | specific_capacity | 182 | inherited | the specific capacities of PNHEOF are 182, 170, 158, 152, and 140 mAh/g at 0.1,  |
| 3 | PNHEOF | specific_capacity | 170 | inherited | the specific capacities of PNHEOF are 182, 170, 158, 152, and 140 mAh/g at 0.1,  |
| 4 | PNHEOF | specific_capacity | 158 | inherited | the specific capacities of PNHEOF are 182, 170, 158, 152, and 140 mAh/g at 0.1,  |
| 5 | PNHEOF | specific_capacity | 152 | inherited | the specific capacities of PNHEOF are 182, 170, 158, 152, and 140 mAh/g at 0.1,  |
| 6 | PNHEOF | specific_capacity | 140 | inherited | the specific capacities of PNHEOF are 182, 170, 158, 152, and 140 mAh/g at 0.1,  |
| 11 | PNHEOF||HC pouch | capacity_retention | 80 | approx | the 1.03 Ah Na-ion pouch full cells exhibit a stable operational duration of 400 |

## P050（2 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 3 | Na4MnV(PO4)3/C | initial_coulombic_efficiency | 95.9 | approx | Na4MnV(PO4)3/C shows a charge capacity of 111.3 mAh/g, and a discharge capacity  |
| 4 | Na4MnV(PO4)3/C | energy_density | 368 | approx | The energy density of Na4MnV(PO4)3/C is calculated to be up to 368 Wh kg<sup>-</ |

## P054（7 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | NMFPPNb-2 | specific_capacity | 101.1 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |
| 3 | NMFPPNb-2 | specific_capacity | 97.4 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |
| 4 | NMFPPNb-2 | specific_capacity | 93.1 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |
| 5 | NMFPPNb-2 | specific_capacity | 90.2 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |
| 6 | NMFPPNb-2 | specific_capacity | 85.3 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |
| 7 | NMFPPNb-2 | specific_capacity | 78.8 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |
| 8 | NMFPPNb-2 | specific_capacity | 71.3 | inherited | At rates of 0.1, 0.2, 0.5, 1, 2, 5, and 10 C, the discharge capacities of NMFPPN |

## P056（1 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 6 | Na3V1.5Cr0.5(PO4)3 | specific_capacity | 97.5 | computed | the capacity of 97.5 mAh/g can be obtained at 1 C under -20°C, as well as a capa |

## P058（12 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 3 | NVP (γ=0) | specific_capacity | 100 | conflict, approx | with reversible capacities of ≈100mAhg-1 |
| 9 | γ=0.25 | specific_capacity | 90 | conflict | but with slightly lower discharge capacities of 90 and 98mAhg-1 , respectively |
| 11 | γ=0.75 | capacity_retention | 90 | conflict | Mn-rich cathodes γ=0.75 and 1) exhibit noticeable capacity decay (90% and 82% of |
| 13 | γ=1 | specific_capacity | 60 | conflict | particularly, the capacities of γ=1 endmember decline to 60 mAh/g at 5C rate |
| 14 | γ=0.25 and 0.5 | specific_capacity | 110 | conflict | which enhance their capacities to 110 mAh/g |
| 16 | γ=0.25 and 0.5 | energy_density | 400 | conflict | the energy densities of γ=0.25 and 0.5 cathodes are found to be slightly higher  |
| 18 | γ=0.25 and 0.5 | specific_capacity | 91 | conflict | the Mn-lean cathodes deliver capacities greater than 91 mAh/g at 1C for 50 cycle |
| 20 | γ=0.75 | specific_capacity | 90 | conflict | the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g |
| 21 | γ=0.75 | specific_capacity | 75 | conflict | the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g |
| 22 | γ=1 | specific_capacity | 90 | conflict | the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g |
| 23 | γ=1 | specific_capacity | 45 | conflict | the capacities of γ=0.75 and 1 cathodes rapidly decay from 90 to 75 and 45 mAh/g |
| 24 | Na3.75V1.25Mn0.75(PO4)3//hard carbon | specific_capacity | 74 | conflict, approx | The full cell delivers capacities of ≈74mAhg-1 at 1C rate and retains 70% of it  |

## P061（1 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 12 | NMCP | energy_density | 470 | approx | yielding a high energy density of ≈470 Wh kg<sup>-1</sup> |

## P064（3 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 4 | Na3.2Ni0.2V1.8(PO4)2F2O | capacity_retention | 85 | approx | a stable discharge capacity of 107 mAh/g after 900 cycles with a capacity retent |
| 11 | Na3.2Ni0.2V1.8(PO4)2F2O | average_voltage | 3.85 | approx | which lead to an average operation voltage of 3.85 V |
| 14 | Na3.2Ni0.2V1.8(PO4)2F2O||HC full cell | capacity_retention | 85 | approx | 83 mAh/g capacity was maintained after 500 cycles, which corresponds to 85% capa |

## P073（11 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | NFPP-E | specific_capacity | 113.0 | inherited | It delivered discharge capacities of 113.0 mAh g<sup>-1</sup> and 108.3 mAh/g at |
| 3 | NFPP-E | specific_capacity | 108.3 | inherited | and 108.3 mAh/g at 0.05 C and 0.1~C~(1~C=120~mA~g-1) |
| 4 | NFPP-E | specific_capacity | 80.3 | inherited | even up to 20C, there was still 80.3 mAh/g remaining |
| 5 | NFPP-E and NFPP-C | capacity_retention | 100 | inherited, approx | The inset of Fig. 2a presents the cycling stability of both electrodes at 0.05 C |
| 6 | NFPP-E and NFPP-C | initial_coulombic_efficiency | 100 | approx | Also, the initial Coulombic ef<sup>fi</sup>ciency (ICE) was nearly 100% for both |
| 7 | NFPP-E | capacity_retention | 85.0 | inherited | Figure 2d displays the cycling per formance at 0.2 C and 0.5 C for 250 cycles an |
| 8 | NFPP-E | capacity_retention | 84.0 | inherited | capacity retention of 85.0% and 84.0% could be obtained |
| 9 | NFPP-E | capacity_retention | 69.1 | inherited | Capacity retention of 69.1% and 57.2% for NFPP-E and NFPP-C, respectively |
| 10 | NFPP-C | capacity_retention | 57.2 | inherited, pairing | 57.2% for NFPP-E and NFPP-C, respectively, was achieved after 4400 cycles |
| 11 | NFPP-E | specific_capacity | 95.0 | pairing | the speci<sup>fi</sup>c capacity of NFPP-E could reach 95.0mAhg-1 and 84.7 mAh/g |
| 13 | NFPP-E | capacity_retention | 92.1 | computed, pairing | The cycling stability of NFPP-E electrode at-20°C and 50°C remained outstanding, |

## P079（12 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 9 | KVOP | specific_capacity | 107 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 10 | KVOP | specific_capacity | 91 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 11 | KVOP | specific_capacity | 84 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 12 | KVOP | specific_capacity | 76 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 13 | KVOP | specific_capacity | 71 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 14 | KVOP | specific_capacity | 64 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 15 | KVOP | specific_capacity | 58 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 16 | KVOP | specific_capacity | 52 | pairing | KVOP delivered 107, 91, 84, 76, 71, 64, 58 and 52 mAh/g at 25, 50, 100, 200, 300 |
| 18 | NaVOP | specific_capacity | 71 | computed | In contrast, NaVOP showed significant capacity fading from 71 to 41 mAh/g when t |
| 19 | NaVOP | specific_capacity | 41 | computed | In contrast, NaVOP showed significant capacity fading from 71 to 41 mAh/g when t |
| 20 | NaVOP | specific_capacity | 30 | approx | Moreover, <30 mAh/g was remained at higher current densities (750mAg-1) |
| 27 | KVOP | specific_capacity | 111 | pairing | both KVOP and NaVOP exhibited lower initial capacities of 111 and 70 mAh/g , res |

## P082（3 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 9 | ZnFeHCF-0 | capacity_retention | 44.2 | approx | the ZnFeHCF-2 shows the highest capacity retention of 76.5% after 500 cycles whi |
| 14 | ZnFeHCF-2 | diffusion_coefficient | 1e-9 | approx | The calculated Na-ion difusion coeficients of the ZnFeHCF-2 based on GITT are ma |
| 19 | ZnFeHCF-0 | capacity_retention | 50 | approx | the ZnFeHCF-2 shows capacity retention as high as 58.5% even after 2000 cycles w |

## P083（12 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | Co0.7Ni0.3HCF | specific_capacity | 142.2 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 3 | Co0.7Ni0.3HCF | specific_capacity | 137.0 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 4 | Co0.7Ni0.3HCF | specific_capacity | 134.4 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 5 | Co0.7Ni0.3HCF | specific_capacity | 132.3 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 6 | Co0.7Ni0.3HCF | specific_capacity | 129.4 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 7 | Co0.7Ni0.3HCF | specific_capacity | 126.3 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 8 | Co0.7Ni0.3HCF | specific_capacity | 121.7 | pairing | Co0.7Ni0.3HCF could deliver 142.2, 137.0, 134.4, 132.3, 129.4, 126.3 and 121.7 m |
| 17 | Co0.7Ni0.3HCF | capacity_retention | 83.4 | computed | it exhibits a high specific capacity of 109 mAh/g at 0.1 C and 83.4% capacity re |
| 20 | Co0.7Ni0.3HCF | specific_capacity | 120 | approx | It delivers an initial capacity of about 120 mAh/g at a high rate of 5C with cap |
| 21 | Co0.7Ni0.3HCF | capacity_retention | 78.9 | pairing | It delivers an initial capacity of about 120 mAh/g at a high rate of 5C with cap |
| 23 | CoHCF | specific_capacity | 110 | approx | As a comparison, CoHCF only exhibits about 110 mAh/g and maintains 61.9% and 59. |
| 24 | CoHCF | capacity_retention | 61.9 | pairing | As a comparison, CoHCF only exhibits about 110 mAh/g and maintains 61.9% and 59. |

## P084（2 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 4 | composite 1 (PB/MoS2) | capacity_retention | 98 | approx | capacity remains steady with an outstanding capacity retention of ≈98% after 10  |
| 7 | composite 1 (PB/MoS2) | capacity_retention | 97 | approx | capacity also remains stable, with a capacity retention of ≈97% after 10 000 cha |

## P089（4 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 12 | MnHCF@PEDOT-20 | specific_capacity | 100.3 | conflict | As the current rate increases from 0.1 to 0.2, 0.5, 1, 2, 5, 10, and 20C, the re |
| 13 | MnHCF@PEDOT-20 | specific_capacity | 90.1 | conflict | As the current rate increases from 0.1 to 0.2, 0.5, 1, 2, 5, 10, and 20C, the re |
| 18 | MnHCF@PEDOT-20 | capacity_retention | 78.2 | conflict | a long cycle life with a retained capacity of 74.4 mAh/g (78.2%) at 10C aer 100 |
| 23 | MnHCF@PEDOT-20 | specific_capacity | 87.0 | conflict | MnHCF@PEDOT-20 delivers a high capacity of 87.0 mAh/g and retains 71.5 mAh/g (82 |

## P096（3 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 5 | NFCN-2 | capacity_retention | 70 | approx | The NFCN-2 electrode delivered 85.5 mAh/g with capacity retentions of \~70% afte |
| 6 | NFCN-1, NFCN-2, NFCN-3, NFCN-4 | specific_capacity | 120 | approx | the discharge capacities for four various electrodes are around 120 mAh/g |
| 7 | NFCN-1 | initial_coulombic_efficiency | 79.8 | pairing | the initial Coulombic eficiencies (ICE) are calculated to be 79.8%, 92.7%, 187.6 |

## P099（15 行待核）

| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |
|---|---|---|---|---|---|
| 2 | C-FeHCF | specific_capacity | 122.6 | conflict, pairing | The initial discharge capacities of C-FeHCF and H-FeHCF cathodes are 122.6 and 1 |
| 6 | H-FeHCF | specific_capacity | 80.3 | computed | the maintained capacity of the H-FeHCF electrode was only **¶45.** 80.3mAhg-1 ,  |
| 9 | C-FeHCF | specific_capacity | 126.9 | conflict | Clearly, the initial discharge capacity of C-FeHCF was 126.9mAhg-1 at 0.1 C |
| 11 | H-FeHCF | specific_capacity | 126.9 | conflict | For the H-FeHCF cathode, the initial discharge capacity at 0.1 C is 126.9mAhg-1 |
| 12 | C-FeHCF | specific_capacity | 122.6 | conflict, pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 13 | C-FeHCF | specific_capacity | 121 | pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 14 | C-FeHCF | specific_capacity | 121.6 | pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 15 | C-FeHCF | specific_capacity | 119.8 | pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 16 | C-FeHCF | specific_capacity | 115.7 | pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 17 | C-FeHCF | specific_capacity | 110.2 | pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 18 | C-FeHCF | specific_capacity | 102.2 | pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 19 | C-FeHCF | specific_capacity | 77.8 | conflict, pairing | the C-FeHCF cathode occupies a superior rate performance of 122.6, 121, 121.6, 1 |
| 20 | C-FeHCF | specific_capacity | 95.8 | conflict | the initial discharge capacity of the C-FeHCF cathode is 95.8mAhg-1 at 10 C and  |
| 22 | C-FeHCF | capacity_retention | 87.3 | conflict | the initial discharge capacity of the C-FeHCF cathode is 95.8mAhg-1 at 10 C and  |
| 25 | C-FeHCF | capacity_retention | 63.5 | conflict | At an ultrahigh current density of 50 C, its capacity retention was 63.5% (compa |
