# 实际执行的查询

## Q-inventory  每篇论文分别抽到了哪些实体与关系，证据覆盖到什么程度

- 状态：`answered`
- 回答：按篇统计：P1 (10.5555/demo.2023.001): 10 段, 21 实体 (Conclusion=4, Dataset=1, ExternalWork=1, Material=2, Method=8, Metric=2, Researcher=1, Task=2), 15 条关系, 证据覆盖 100%；P2 (10.5555/demo.2024.002): 10 段, 17 实体 (Conclusion=5, Dataset=1, ExternalWork=1, Material=2, Method=7, Metric=1), 14 条关系, 证据覆盖 100%

证据（前 5 条）：

> P1 · p-001 · 「Here we report argyrodite Li6PS5Cl pellets prepared by a two-step sintering protocol (TSSP).」

> P1 · p-008 · 「We conclude that grain-boundary engineering, rather than compositional change, controls the conductivity of LPSC pellets at room temperature.」

> P1 · p-009 · 「Zhang et al. reported a conductivity of 4.5 mS cm-1 for Li6PS5Cl, considerably higher than our value, but their pellets were sintered at 700 C and quenched, a schedule we did not reproduce.」

> P1 · p-009 · 「Zhang et al. reported a conductivity of 4.5 mS cm-1 for Li6PS5Cl, considerably higher than our value, but their pellets were sintered at 700 C and quenched, a schedule we did not reproduce.」

> P1 · p-010 · 「Activation energy determination and long-term cycling were not performed, and we report no value for either.」


## Q-metric_values  同一指标在不同论文/条件下报告了哪些数值，哪些不可合并

- 状态：`answered`
- 回答：共 2 个指标有数值观测；其中 1 个指标在跨篇出现数值差异，已保留为并行记录，未做平均或合并。

| 指标 | 论文 | 数值 | 条件 | 段落 |
|---|---|---|---|---|
| conductivity | P1 | 3.2 mS cm-1 | at 25 C | p-001 |
| conductivity | P1 | 3.1 mS cm-1 | at 25 C | p-006 |
| conductivity | P1 | 4.5 mS cm-1 | at 700 C | p-009 |
| conductivity | P2 | 1.1 mS cm-1 | at 25 C | q-004 |
| conductivity | P2 | 0.8 mS cm-1 | 30 days of storage | q-006 |
| purity | P1 | 98 percent | at 25 C | p-001 |

证据（前 5 条）：

> P1 · p-006 · 「The bulk resistance measured by EIS corresponds to a conductivity of 3.1 mS cm-1, and the grain-boundary resistance contributes the remaining 0.1 mS cm-1 at 25 C.」

> P2 · q-006 · 「Electrochemical impedance spectroscopy was repeated after 30 days of storage, and the conductivity decreased to 0.8 mS cm-1.」


## Q-alias_audit  跨篇同名对象的合并依据，哪些必须保持分离

- 状态：`answered`
- 回答：合并 6 组别名（其中跨篇 3 组，均标注 merge_scope=definition_only）；明确拒绝合并 4 组同名对象；0 组仅列为待定候选，未合并。

证据（前 5 条）：

> P1 · p-001 · 「Here we report argyrodite Li6PS5Cl pellets prepared by a two-step sintering protocol (TSSP).」

> P1 · p-003 · 「The two-step sintering protocol is a variant of the conventional sintering protocol.」

> P1 · p-003 · 「We applied the conventional sintering protocol to the Li6PS5Cl precursor as a control.」

> P1 · p-003 · 「We applied the conventional sintering protocol to the Li6PS5Cl precursor as a control.」

> P1 · p-004 · 「X-ray diffraction (XRD) patterns were collected on a Bruker D8 diffractometer, and phase identification used reference entries from the ICSD database.」


## Q-contradictions  是否存在有证据的对立结论，哪些只是并存而非矛盾

- 状态：`answered`
- 回答：发现 1 条有原文证据的对立结论，均保留为未解决冲突，没有强行合并。

证据（前 5 条）：

> P2 · q-007 · 「Zhang et al. attributed the high conductivity of Li6PS5Cl to bulk transport.」

> P2 · q-007 · 「However, our impedance analysis indicates that the bulk contribution is minor and that grain boundaries dominate, which contradicts the earlier interpretation.」

> P2 · q-007 · 「However, our impedance analysis indicates that the bulk contribution is minor and that grain boundaries dominate, which contradicts the earlier interpretation.」


