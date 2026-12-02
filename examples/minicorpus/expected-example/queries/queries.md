# 实际执行的查询

## Q-inventory  每篇论文分别抽到了哪些实体与关系，证据覆盖到什么程度

- 状态：`answered`
- 回答：按篇统计：P1 (10.5555/demo.2023.001): 6 段, 13 实体 (Conclusion=4, ExternalWork=1, Material=1, Method=4, Metric=2, Researcher=1), 7 条关系, 证据覆盖 100%；P2 (10.5555/demo.2024.002): 6 段, 8 实体 (Conclusion=3, ExternalWork=1, Material=2, Method=1, Metric=1), 6 条关系, 证据覆盖 100%

证据（前 5 条）：

> P1 · p-001 · 「Here we report argyrodite Li6PS5Cl (LPSC) pellets prepared by a two-step sintering protocol (TSSP).」

> P1 · p-002 · 「We propose that the discrepancy arises from grain-boundary resistance rather than from bulk transport, and we compare pellets sintered at 500 C and at 650 C.」

> P1 · p-005 · 「We conclude that grain-boundary engineering, rather than compositional change, controls the conductivity of LPSC pellets at room temperature.」

> P1 · p-006 · 「Zhang et al. reported a conductivity of 4.5 mS cm-1 for Li6PS5Cl, considerably higher than our value, but their pellets were sintered at 700 C.」

> P1 · p-006 · 「Zhang et al. reported a conductivity of 4.5 mS cm-1 for Li6PS5Cl, considerably higher than our value, but their pellets were sintered at 700 C.」


## Q-metric_values  同一指标在不同论文/条件下报告了哪些数值，哪些不可合并

- 状态：`answered`
- 回答：共 2 个指标有数值观测；其中 1 个指标在跨篇出现数值差异，已保留为并行记录，未做平均或合并。

| 指标 | 论文 | 数值 | 条件 | 段落 |
|---|---|---|---|---|
| conductivity | P1 | 3.2 mS cm-1 | at 25 C | p-001 |
| conductivity | P1 | 3.1 mS cm-1 | 未报告 | p-004 |
| conductivity | P1 | 4.5 mS cm-1 | at 700 C | p-006 |
| conductivity | P2 | 1.1 mS cm-1 | at 25 C | q-002 |
| conductivity | P2 | 0.8 mS cm-1 | 30 days of storage | q-004 |
| purity | P1 | 98 percent | at 25 C | p-001 |

证据（前 5 条）：

> P1 · p-004 · 「The Nyquist plots were fitted with an equivalent circuit, and the bulk resistance measured by EIS corresponds to a conductivity of 3.1 mS cm-1.」

> P2 · q-004 · 「Electrochemical impedance spectroscopy was repeated after 30 days of storage, and the conductivity decreased to 0.8 mS cm-1.」


## Q-alias_audit  跨篇同名对象的合并依据，哪些必须保持分离

- 状态：`answered`
- 回答：合并 6 组别名（其中跨篇 2 组，均标注 merge_scope=definition_only）；明确拒绝合并 2 组同名对象；0 组仅列为待定候选，未合并。

证据（前 5 条）：

> P1 · p-001 · 「Here we report argyrodite Li6PS5Cl (LPSC) pellets prepared by a two-step sintering protocol (TSSP).」

> P1 · p-004 · 「The Nyquist plots were fitted with an equivalent circuit, and the bulk resistance measured by EIS corresponds to a conductivity of 3.1 mS cm-1.」

> P1 · p-006 · 「Zhang et al. reported a conductivity of 4.5 mS cm-1 for Li6PS5Cl, considerably higher than our value, but their pellets were sintered at 700 C.」

> P2 · q-002 · 「The pellets reached an ionic conductivity of 1.1 mS cm-1 at 25 C, substantially lower than the 3.2 mS cm-1 reported by Zhang et al. (2023).」

> P2 · q-005 · 「Zhang et al. attributed the high conductivity of Li6PS5Cl to bulk transport.」


## Q-contradictions  是否存在有证据的对立结论，哪些只是并存而非矛盾

- 状态：`answered`
- 回答：发现 1 条有原文证据的对立结论，均保留为未解决冲突，没有强行合并。

证据（前 5 条）：

> P2 · q-005 · 「Zhang et al. attributed the high conductivity of Li6PS5Cl to bulk transport.」

> P2 · q-005 · 「However, our impedance analysis indicates that the bulk contribution is minor and that grain boundaries dominate, which contradicts the earlier interpretation.」

> P2 · q-005 · 「However, our impedance analysis indicates that the bulk contribution is minor and that grain boundaries dominate, which contradicts the earlier interpretation.」


