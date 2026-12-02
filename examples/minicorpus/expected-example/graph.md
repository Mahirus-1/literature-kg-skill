# 文献知识图谱（可读版）

> 节点与边均可回到 `paper_id` + `paragraph_id` + 原文短引；位置是 JATS 段落 ID，**不是 PDF 页码**。

```mermaid
graph LR
  E_MI_conductivity {{conductivity}}
  E_MA_li6ps5cl_P1 ([Li6PS5Cl])
  E_ME_electrochemical_impedance_spectroscopy [[Electrochemical impedance spect…]]
  E_MA_li6ps5cl_P2 ([Li6PS5Cl])
  E_ME_two_step_sintering_protocol [[two-step sintering protocol]]
  E_ME_x_ray_diffraction [[X-ray diffraction]]
  E_EW_zhang_et_al_P2 [/Zhang et al./]
  E_CO_here_we_report_argyrodite_li6ps5cl_lpsc_pell_P1 (Here we report argyrodite Li6PS…)
  E_CO_we_propose_that_the_discrepancy_arises_from_P1 (We propose that the discrepancy…)
  E_CO_we_conclude_that_grain_boundary_engineering_P1 (We conclude that grain-boundary…)
  E_CO_zhang_et_al_reported_a_conductivity_of_4_5_m_P1 (Zhang et al. reported a conduct…)
  E_EW_zhang_et_al_P1 [/Zhang et al./]
  E_ME_bruker_d8_diffractometer [[Bruker D8 diffractometer]]
  E_MI_purity {{purity}}
  E_RS_zhang_P1 {Zhang}
  E_CO_zhang_et_al_attributed_the_high_conductivity_P2 (Zhang et al. attributed the hig…)
  E_CO_our_impedance_analysis_indicates_that_the_bu_P2 (our impedance analysis indicate…)
  E_CO_we_conclude_that_the_conductivity_of_li6ps5c_P2 (We conclude that the conductivi…)
  E_MA_li2s_P2 ([Li2S])
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe ((Two-step sintering of argyrodit…))
  E_PA_interfacial_resistance_limits_ionic_transpor ((Interfacial resistance limits i…))
  E_MA_li6ps5cl_P1 -->|prepared_by| E_ME_two_step_sintering_protocol
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_here_we_report_argyrodite_li6ps5cl_lpsc_pell_P1
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_we_propose_that_the_discrepancy_arises_from_P1
  E_ME_electrochemical_impedance_spectroscopy -->|measures 3.1mS cm-1| E_MI_conductivity
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_we_conclude_that_grain_boundary_engineering_P1
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_zhang_et_al_reported_a_conductivity_of_4_5_m_P1
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|cites| E_EW_zhang_et_al_P1
  E_EW_zhang_et_al_P1 -->|distinct_from| E_EW_zhang_et_al_P2
  E_MA_li6ps5cl_P1 -->|distinct_from| E_MA_li6ps5cl_P2
  E_PA_interfacial_resistance_limits_ionic_transpor -->|cites| E_EW_zhang_et_al_P2
  E_ME_electrochemical_impedance_spectroscopy -->|measures 0.8mS cm-1| E_MI_conductivity
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_zhang_et_al_attributed_the_high_conductivity_P2
  E_CO_our_impedance_analysis_indicates_that_the_bu_P2 -->|contradicts| E_CO_zhang_et_al_attributed_the_high_conductivity_P2
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_our_impedance_analysis_indicates_that_the_bu_P2
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_we_conclude_that_the_conductivity_of_li6ps5c_P2
```

## 实体（按提及次数）

| 实体 | 类型 | 论文 | 合并范围 | 提及 | 首个段落 |
|---|---|---|---|---|---|
| conductivity | Metric | P1, P2 | definition_only | 10 | P1 · p-001 |
| Li6PS5Cl | Material | P1 | paper_scope | 4 | P1 · p-001 |
| Electrochemical impedance spectroscopy | Method | P1, P2 | definition_only | 4 | P1 · p-004 |
| Li6PS5Cl | Material | P2 | paper_scope | 3 | P2 · q-001 |
| two-step sintering protocol | Method | P1 | paper_scope | 2 | P1 · p-001 |
| X-ray diffraction | Method | P1 | paper_scope | 2 | P1 · p-003 |
| Zhang et al. | ExternalWork | P2 | paper_scope | 2 | P2 · q-002 |
| Here we report argyrodite Li6PS5Cl (LPSC) pelle… | Conclusion | P1 | paper_scope | 1 | P1 · p-001 |
| We propose that the discrepancy arises from gra… | Conclusion | P1 | paper_scope | 1 | P1 · p-002 |
| We conclude that grain-boundary engineering, ra… | Conclusion | P1 | paper_scope | 1 | P1 · p-005 |
| Zhang et al. reported a conductivity of 4.5 mS … | Conclusion | P1 | paper_scope | 1 | P1 · p-006 |
| Zhang et al. | ExternalWork | P1 | paper_scope | 1 | P1 · p-006 |
| Bruker D8 diffractometer | Method | P1 | paper_scope | 1 | P1 · p-003 |
| purity | Metric | P1 | paper_scope | 1 | P1 · p-001 |
| Zhang | Researcher | P1 | paper_scope | 1 | P1 · p-006 |
| Zhang et al. attributed the high conductivity o… | Conclusion | P2 | paper_scope | 1 | P2 · q-005 |
| our impedance analysis indicates that the bulk … | Conclusion | P2 | paper_scope | 1 | P2 · q-005 |
| We conclude that the conductivity of Li6PS5Cl p… | Conclusion | P2 | paper_scope | 1 | P2 · q-006 |
| Li2S | Material | P2 | paper_scope | 1 | P2 · q-003 |
| Two-step sintering of argyrodite Li6PS5Cl pelle… | Paper | P1 | paper_scope | 0 | P1 · manifest |
| Interfacial resistance limits ionic transport i… | Paper | P2 | paper_scope | 0 | P2 · manifest |

## 别名与非合并处置

| 处置 | 对象 | 论文 | 理由 |
|---|---|---|---|
| 合并 | Li6PS5Cl / LPSC | P1 | paper_scope |
| 合并 | two-step sintering protocol / TSSP | P1 | paper_scope |
| 合并 | X-ray diffraction / XRD | P1 | paper_scope |
| 合并 | Electrochemical impedance spectroscopy / EIS | P1 | paper_scope |
| 合并 | Electrochemical impedance spectroscopy / EIS | P1, P2 | definition_only |
| 合并 | conductivity | P1, P2 | definition_only |
| 保持分离 | Zhang et al. | P1, P2 | 实例级对象，同名不等于同一样品 |
| 保持分离 | Li6PS5Cl | P1, P2 | 实例级对象，同名不等于同一样品 |
