# 别名与合并政策

## 一句话

**同名只是线索，不是证据。** 合并要有原文依据，拒绝合并也要留下理由。

## 1. 类型分域

| 类型 | 跨篇行为 | 理由 |
|---|---|---|
| Material | 永不自动合并 | 同一种化学式在不同论文里是不同批次、不同供应商、不同样品 |
| Dataset | 永不自动合并 | 同名队列通常是不同时间快照或不同子集 |
| Conclusion | 永不自动合并 | 主张属于具体论文，跨篇合并会把两篇的结论混成一个 |
| ExternalWork | 永不自动合并 | `Zhang et al.` 在不同论文里可能指不同工作 |
| Researcher | 只按论文分域 | 同名作者可能是不同人；需要外部消歧，不在本技能范围内 |
| Method / Task / Metric | 可跨篇合并，但仅限 `definition_only` | 合并的是"定义"，`instance_identity` 保持 `not_verified` |

`merge_scope=definition_only` + `instance_identity=not_verified` 是本技能对
"相同通用方法术语不代表两篇使用了相同模型实例"这条要求的直接实现：
节点合并了，但**明确写下没有验证什么**（训练实例、超参、实现、样本、实验条件）。

## 2. 同篇内的合并信号（按强度）

| 信号 | 判定 | 置信度 |
|---|---|---|
| 归一化后完全相同（大小写、连字符、希腊字母、标点归一） | 合并 | 0.95 |
| 缩写 ↔ 全称，且全称在本文中有定义（`Full Name (ABBR)` 或 `ABBR (Full Name)`） | 合并 | 0.95 |
| 去掉通用头名词后相同（`X model` vs `X`） | 合并 | 0.85 |
| 词序不同但词集相同且编辑相似度 ≥ 0.85 | **不合并**，记 `same_as_candidate` | 0.3–0.7 |

通用头名词表（`HEAD_WORDS`）：`method / model / approach / framework / algorithm / pipeline /
network / architecture / tool / protocol / assay / classifier / system / workflow / platform` 等。

## 3. 跨篇合并的唯一通道

必须同时满足：

1. 类型 ∈ {Method, Task, Metric}；
2. 归一化表面相同，或缩写↔全称且任一篇有定义；
3. 没有触发任何"不可合并守卫"。

守卫（任一命中即拒绝）：

- 数字后缀不同：`Cu-1` vs `Cu-2`、`sample 3` vs `sample 4`；
- 版本号不同：`v1.2` vs `v2.0`、`ResNet-50` vs `ResNet-101`；
- 一方带 `our` / `this study` 的所有格修饰，另一方是被引用的他人工作；
- 实例级类型（Material/Dataset/Conclusion/Researcher/ExternalWork）；
- 条件或规模不同且名称里含规模信息（`n=100 cohort` vs `n=500 cohort`）。

拒绝时写三条记录：

```json
// alias.non_merges
{"type": "Material", "surface": "Li6PS5Cl", "papers": ["P1", "P2"],
 "decision": "kept_separate", "entity_ids": ["E:MA:li6ps5cl@P1", "E:MA:li6ps5cl@P2"],
 "reason": "Material is instance-level; a shared term is not evidence of a shared sample, cohort or dataset"}

// relations 里补一条显式负边
{"predicate": "distinct_from", "evidence_type": "policy", "polarity": "negative"}

// conflicts 里补一条冲突
{"kind": "same_name_different_instance", "resolution": "kept_separate"}
```

## 4. 示例（来自 `examples/minicorpus`）

| 情形 | 处置 | 结果 |
|---|---|---|
| 同篇：`Li6PS5Cl` 与 `LPSC` | 合并（缩写定义） | 一个节点，`surface_forms` 两个 |
| 同篇：`two-step sintering protocol` 与 `TSSP` | 合并（缩写定义） | 一个节点 |
| 跨篇：`XRD`（P1 定义，P2 使用） | 合并，`definition_only` | 一个节点，两篇都指向它 |
| 跨篇：`Li6PS5Cl`（两篇） | **拒绝合并** | 两个节点 + `distinct_from` + 冲突记录 |
| 跨篇：`conductivity` | 合并，`definition_only` | 一个节点；数值在 `observations` 里各自保留 |
| 跨篇：`Zhang et al.` | **拒绝合并** | 两个 `ExternalWork` 节点 |

## 5. 不做的事

- 不做基于嵌入的模糊聚类：不可复现，也无法给出可核对的合并依据。
- 不做跨语言翻译对齐：中文论文与英文论文的同义术语需要人工确认。
- 不合并"看起来是同一件事"的对象：宁可多一个节点，也不要少一条边界。
