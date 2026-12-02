# 实体与关系 schema

## 实体（`entities[]`）

| 类型 | 代码 | 含义 | 跨篇合并 | 说明 |
|---|---|---|---|---|
| Researcher | `RS` | 文中出现的人或作者组 | 只按论文分域 | 与 `ExternalWork` 不同：前者是文中署名的人，后者是被引用的工作 |
| Material | `MA` | 化学式、样品、批次、材料、物理对象 | **不合并** | `Li6PS5Cl` 在两篇里是两个样品，除非原文写明同一批 |
| Method | `ME` | 模型、算法、表征手段、流程、仪器 | 仅 `definition_only` | 合并的是"定义"，不是训练出的实例 |
| Task | `TA` | 预测/分类/分割等任务 | 仅 `definition_only` | 任务定义相同不代表数据集相同 |
| Metric | `MI` | AUC、RMSE、电导率、产率等指标名 | 仅 `definition_only` | 指标名合并；数值挂 `observations`，不挂节点 |
| Dataset | `DA` | 命名数据集、队列、数据库 | **不合并** | 同名队列在不同论文里通常是不同快照 |
| Conclusion | `CO` | 论文主张的一句话结论 | **不合并** | 每篇论文的主张各自独立 |
| ExternalWork | `EW` | 被引用的其他工作 | **不合并** | `Smith et al.` / `Smith 2020` 分别建节点 |
| Paper | `PA` | 本图谱中的一篇论文 | — | 由 manifest 生成，不来自正文 |

字段：

```json
{
  "id": "E:ME:electrochemical-impedance-spectroscopy",
  "type": "Method",
  "canonical": "Electrochemical impedance spectroscopy",
  "surface_forms": ["Electrochemical impedance spectroscopy", "EIS"],
  "papers": ["P1", "P2"],
  "n_mentions": 4,
  "merge_scope": "definition_only",
  "instance_identity": "not_verified",
  "merge_caveat": "same named artefact; the trained instance ... are not verified",
  "first_seen": {"paper_id": "P1", "paragraph_id": "p-004", "quote": "..."}
}
```

ID 规则：`E:{类型代码}:{canonical 的 slug}`；实例级对象追加 `@{paper_id}`，例如
`E:MA:li6ps5cl@P1` 与 `E:MA:li6ps5cl@P2`。ID 与论文数量无关，因此增量加论文不会重编号。

## 提及（`mentions[]`）

一条提及 = 一个实体在一段原文里的一次字面出现。

```json
{
  "mention_id": "M:P1:6d0f2a11",
  "entity_id": "E:MA:li6ps5cl@P1",
  "paper_id": "P1",
  "paragraph_id": "p-001",
  "surface": "Li6PS5Cl",
  "span": [39, 47],
  "quote": "Here we report argyrodite Li6PS5Cl (LPSC) pellets ...",
  "position_kind": "jats_paragraph_id"
}
```

`text[span[0]:span[1]] == surface` 必须成立，由 `kg_validate.py` 强制检查。

## 关系（`relations[]`）

| 谓词 | 主语 → 宾语 | 方向语义 | 典型线索 |
|---|---|---|---|
| `uses` | Method → Material / Dataset / Task / Method | 方法使用了对象 | use / employ / apply / based on |
| `prepared_by` | Material → Method | 样品由该方法制备 | prepared / synthesised / sintered |
| `evaluated_on` | Method → Dataset / Task | 在对象上评测 | evaluated / tested / benchmarked on |
| `measures` | Method → Metric | 方法测得该指标（数值在边上） | 同句出现指标名与数值 |
| `outperforms` | Method → Method | 前者优于后者（可带 `margin`） | outperform / surpass / better than |
| `supports` | Conclusion → Conclusion | 后者支持前者所在主张 | consistent with / corroborate |
| `contradicts` | Conclusion → Conclusion | 两条主张对立 | however / in contrast / contradict |
| `part_of` | 任意 → 任意 | 组成关系 | is part of / a component of |
| `variant_of` | 任意 → 任意 | 变体关系 | a variant / type / class of |
| `cites` | Paper → ExternalWork | 引用 | et al. / (Author, 2020) |
| `reports` | Paper → Conclusion | 论文提出该主张 | 结论句 |
| `same_as_candidate` | 实体 → 实体 | **未定**的同义候选 | 仅字符串相似 |
| `distinct_from` | 实体 → 实体 | 明确不合并 | 实例级同名守卫 |

边字段：

```json
{
  "edge_id": "R:me:1a2b3c4d",
  "subject": "E:ME:eis", "predicate": "measures", "object": "E:MI:conductivity",
  "direction": "subject->object",
  "evidence_type": "direct",
  "asserted_by_this_paper": true,
  "attribution": null,
  "conditions": [{"type": "condition", "text": "at 25 C", "span": [312, 319]}],
  "value": "3.1", "unit": "mS cm-1", "margin": null, "polarity": "positive",
  "confidence": 0.8,
  "evidence": [{"paper_id": "P1", "paragraph_id": "p-004", "quote": "...", "sentence": "..."}],
  "undetermined": false,
  "note": null
}
```

## 观测（`observations[]`）

数值不放在指标节点上，而是单独成表，这样同一指标的不同取值可以并存而不互相覆盖：

```json
{
  "observation_id": "O:9f3c1e2a",
  "paper_id": "P2", "paragraph_id": "q-002",
  "metric_entity": "E:MI:conductivity", "metric_surface": "conductivity",
  "value": "1.1", "value_num": 1.1, "unit": "mS cm-1",
  "method_entity": null,
  "conditions": [{"type": "condition", "text": "at 25 C"}],
  "evidence_type": "direct", "attribution": "self",
  "quote": "The pellets reached an ionic conductivity of 1.1 mS cm-1 ..."
}
```

`method_entity` 只有在同句出现方法、或同段存在显式 `measures` 边时才填；否则为 `null`，
表示"这个数值没有可归属的方法"，不允许按段落邻近猜测。
