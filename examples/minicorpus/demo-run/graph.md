# 文献知识图谱（可读版）

> 节点与边均可回到 `paper_id` + `paragraph_id` + 原文短引；位置是 JATS 段落 ID，**不是 PDF 页码**。

```mermaid
graph LR
  E_MI_conductivity {{conductivity}}
  E_MA_li6ps5cl_P1 ([Li6PS5Cl])
  E_ME_two_step_sintering_protocol [[two-step sintering protocol]]
  E_ME_electrochemical_impedance_spectroscopy [[Electrochemical impedance spect…]]
  E_EW_zhang_et_al_P2 [/Zhang et al./]
  E_MA_li6ps5cl_P2 ([Li6PS5Cl])
  E_ME_conventional_sintering_protocol [[conventional sintering protocol]]
  E_ME_x_ray_diffraction [[X-ray diffraction]]
  E_CO_here_we_report_argyrodite_li6ps5cl_pellets_p_P1 (Here we report argyrodite Li6PS…)
  E_CO_we_conclude_that_grain_boundary_engineering_P1 (We conclude that grain-boundary…)
  E_CO_zhang_et_al_reported_a_conductivity_of_4_5_m_P1 (Zhang et al. reported a conduct…)
  E_CO_activation_energy_determination_and_long_ter_P1 (Activation energy determination…)
  E_DA_icsd_P1 [(ICSD)]
  E_EW_zhang_et_al_P1 [/Zhang et al./]
  E_MA_li2s_P1 ([Li2S])
  E_ME_of_the_conventional_sintering_protocol [[of the conventional sintering p…]]
  E_ME_the_conventional_sintering_protocol [[the conventional sintering prot…]]
  E_ME_bruker_d8_diffractometer [[Bruker D8 diffractometer]]
  E_ME_outperformed_the_conventional_sintering_prot [[outperformed the conventional s…]]
  E_MI_purity {{purity}}
  E_RS_zhang_P1 {Zhang}
  E_TA_and_conductivity_estimation >and conductivity estimation]
  E_TA_and_phase_identification >and phase identification]
  E_CO_zhang_et_al_attributed_the_high_conductivity_P2 (Zhang et al. attributed the hig…)
  E_CO_our_impedance_analysis_indicates_that_the_bu_P2 (our impedance analysis indicate…)
  E_CO_we_conclude_that_the_interfacial_arc_grows_w_P2 (We conclude that the interfacia…)
  E_CO_our_results_are_consistent_with_the_grain_bo_P2 (Our results are consistent with…)
  E_CO_we_conclude_that_the_conductivity_of_li6ps5c_P2 (We conclude that the conductivi…)
  E_DA_icsd_P2 [(ICSD)]
  E_MA_li2s_P2 ([Li2S])
  E_ME_same_two_step_sintering_protocol [[same two-step sintering protocol]]
  E_ME_same_rietveld_model_the_original_study [[same Rietveld model the origina…]]
  E_ME_we_evaluated_x_ray_diffraction [[We evaluated X-ray diffraction]]
  E_ME_the_same_rietveld_model [[the same Rietveld model]]
  E_ME_outperformed_the_two_step_sintering_protocol [[outperformed the two-step sinte…]]
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe ((Two-step sintering of argyrodit…))
  E_PA_interfacial_resistance_limits_ionic_transpor ((Interfacial resistance limits i…))
  E_MA_li6ps5cl_P1 -->|prepared_by| E_ME_two_step_sintering_protocol
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_here_we_report_argyrodite_li6ps5cl_pellets_p_P1
  E_ME_two_step_sintering_protocol -->|variant_of| E_ME_of_the_conventional_sintering_protocol
  E_ME_conventional_sintering_protocol -->|uses| E_MA_li6ps5cl_P1
  E_ME_the_conventional_sintering_protocol -->|uses| E_MA_li6ps5cl_P1
  E_ME_x_ray_diffraction -->|evaluated_on| E_DA_icsd_P1
  E_ME_x_ray_diffraction -->|evaluated_on| E_TA_and_phase_identification
  E_ME_bruker_d8_diffractometer -->|evaluated_on| E_DA_icsd_P1
  E_ME_bruker_d8_diffractometer -->|evaluated_on| E_TA_and_phase_identification
  E_ME_electrochemical_impedance_spectroscopy -->|measures 3.1mS cm-1| E_MI_conductivity
  E_ME_two_step_sintering_protocol -->|outperforms| E_ME_outperformed_the_conventional_sintering_prot
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_we_conclude_that_grain_boundary_engineering_P1
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_zhang_et_al_reported_a_conductivity_of_4_5_m_P1
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|cites| E_EW_zhang_et_al_P1
  E_PA_two_step_sintering_of_argyrodite_li6ps5cl_pe -->|reports| E_CO_activation_energy_determination_and_long_ter_P1
  E_DA_icsd_P1 -->|distinct_from| E_DA_icsd_P2
  E_EW_zhang_et_al_P1 -->|distinct_from| E_EW_zhang_et_al_P2
  E_MA_li6ps5cl_P1 -->|distinct_from| E_MA_li6ps5cl_P2
  E_MA_li2s_P1 -->|distinct_from| E_MA_li2s_P2
  E_MA_li6ps5cl_P2 -->|prepared_by| E_ME_same_two_step_sintering_protocol
  E_PA_interfacial_resistance_limits_ionic_transpor -->|cites| E_EW_zhang_et_al_P2
  E_ME_same_rietveld_model_the_original_study -->|evaluated_on| E_DA_icsd_P2
  E_ME_we_evaluated_x_ray_diffraction -->|evaluated_on| E_DA_icsd_P2
  E_ME_the_same_rietveld_model -->|evaluated_on| E_DA_icsd_P2
  E_ME_electrochemical_impedance_spectroscopy -->|measures 0.8mS cm-1| E_MI_conductivity
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_zhang_et_al_attributed_the_high_conductivity_P2
  E_CO_our_impedance_analysis_indicates_that_the_bu_P2 -->|contradicts| E_CO_zhang_et_al_attributed_the_high_conductivity_P2
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_our_impedance_analysis_indicates_that_the_bu_P2
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_we_conclude_that_the_interfacial_arc_grows_w_P2
  E_CO_our_results_are_consistent_with_the_grain_bo_P2 -->|supports| E_CO_we_conclude_that_the_interfacial_arc_grows_w_P2
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_our_results_are_consistent_with_the_grain_bo_P2
  E_ME_conventional_sintering_protocol -->|outperforms| E_ME_outperformed_the_two_step_sintering_protocol
  E_PA_interfacial_resistance_limits_ionic_transpor -->|reports| E_CO_we_conclude_that_the_conductivity_of_li6ps5c_P2
```

## 实体（按提及次数）

| 实体 | 类型 | 论文 | 合并范围 | 提及 | 首个段落 |
|---|---|---|---|---|---|
| conductivity | Metric | P1, P2 | definition_only | 12 | P1 · p-001 |
| Li6PS5Cl | Material | P1 | paper_scope | 5 | P1 · p-001 |
| two-step sintering protocol | Method | P1 | paper_scope | 4 | P1 · p-001 |
| Electrochemical impedance spectroscopy | Method | P1, P2 | definition_only | 4 | P1 · p-005 |
| Zhang et al. | ExternalWork | P2 | paper_scope | 4 | P2 · q-002 |
| Li6PS5Cl | Material | P2 | paper_scope | 4 | P2 · q-001 |
| conventional sintering protocol | Method | P1, P2 | definition_only | 2 | P1 · p-003 |
| X-ray diffraction | Method | P1 | paper_scope | 2 | P1 · p-004 |
| Here we report argyrodite Li6PS5Cl pellets prep… | Conclusion | P1 | paper_scope | 1 | P1 · p-001 |
| We conclude that grain-boundary engineering, ra… | Conclusion | P1 | paper_scope | 1 | P1 · p-008 |
| Zhang et al. reported a conductivity of 4.5 mS … | Conclusion | P1 | paper_scope | 1 | P1 · p-009 |
| Activation energy determination and long-term c… | Conclusion | P1 | paper_scope | 1 | P1 · p-010 |
| ICSD | Dataset | P1 | paper_scope | 1 | P1 · p-004 |
| Zhang et al. | ExternalWork | P1 | paper_scope | 1 | P1 · p-009 |
| Li2S | Material | P1 | paper_scope | 1 | P1 · p-004 |
| of the conventional sintering protocol | Method | P1 | paper_scope | 1 | P1 · p-003 |
| the conventional sintering protocol | Method | P1 | paper_scope | 1 | P1 · p-003 |
| Bruker D8 diffractometer | Method | P1 | paper_scope | 1 | P1 · p-004 |
| outperformed the conventional sintering protocol | Method | P1 | paper_scope | 1 | P1 · p-007 |
| purity | Metric | P1 | paper_scope | 1 | P1 · p-001 |
| Zhang | Researcher | P1 | paper_scope | 1 | P1 · p-009 |
| and conductivity estimation | Task | P1 | paper_scope | 1 | P1 · p-002 |
| and phase identification | Task | P1 | paper_scope | 1 | P1 · p-004 |
| Zhang et al. attributed the high conductivity o… | Conclusion | P2 | paper_scope | 1 | P2 · q-007 |
| our impedance analysis indicates that the bulk … | Conclusion | P2 | paper_scope | 1 | P2 · q-007 |
| We conclude that the interfacial arc grows with… | Conclusion | P2 | paper_scope | 1 | P2 · q-008 |
| Our results are consistent with the grain-bound… | Conclusion | P2 | paper_scope | 1 | P2 · q-008 |
| We conclude that the conductivity of Li6PS5Cl p… | Conclusion | P2 | paper_scope | 1 | P2 · q-010 |
| ICSD | Dataset | P2 | paper_scope | 1 | P2 · q-003 |
| Li2S | Material | P2 | paper_scope | 1 | P2 · q-005 |
| same two-step sintering protocol | Method | P2 | paper_scope | 1 | P2 · q-002 |
| same Rietveld model the original study | Method | P2 | paper_scope | 1 | P2 · q-003 |
| We evaluated X-ray diffraction | Method | P2 | paper_scope | 1 | P2 · q-003 |
| the same Rietveld model | Method | P2 | paper_scope | 1 | P2 · q-003 |
| outperformed the two-step sintering protocol | Method | P2 | paper_scope | 1 | P2 · q-009 |
| Two-step sintering of argyrodite Li6PS5Cl pelle… | Paper | P1 | paper_scope | 0 | P1 · manifest |
| Interfacial resistance limits ionic transport i… | Paper | P2 | paper_scope | 0 | P2 · manifest |

## 别名与非合并处置

| 处置 | 对象 | 论文 | 理由 |
|---|---|---|---|
| 合并 | two-step sintering protocol / TSSP | P1 | paper_scope |
| 合并 | X-ray diffraction / XRD | P1 | paper_scope |
| 合并 | Electrochemical impedance spectroscopy / EIS | P1 | paper_scope |
| 合并 | Electrochemical impedance spectroscopy / EIS | P1, P2 | definition_only |
| 合并 | conventional sintering protocol | P1, P2 | definition_only |
| 合并 | conductivity | P1, P2 | definition_only |
| 保持分离 | ICSD | P1, P2 | 实例级对象，同名不等于同一样品 |
| 保持分离 | Zhang et al. | P1, P2 | 实例级对象，同名不等于同一样品 |
| 保持分离 | Li6PS5Cl | P1, P2 | 实例级对象，同名不等于同一样品 |
| 保持分离 | Li2S | P1, P2 | 实例级对象，同名不等于同一样品 |
