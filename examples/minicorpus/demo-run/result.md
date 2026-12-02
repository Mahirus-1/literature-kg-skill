# demo-minicorpus-001

状态：`success`　技能版本：1.0.0　生成时间：2026-12-02T14:14:31+00:00

## 一句话结果

在 2 篇文献、20 个段落上抽出 37 个实体、33 条关系、6 条带条件的数值观测；6 组别名合并、4 组明确不合并、6 处冲突保留未解决；4 个查询实际执行并可回到原文。

## 输入

- **P1** Two-step sintering of argyrodite Li6PS5Cl pellets with high ionic conductivity（10.5555/demo.2023.001），10 段，文件 `primary-material.json`
- **P2** Interfacial resistance limits ionic transport in commercial Li6PS5Cl pellets（10.5555/demo.2024.002），10 段，文件 `secondary-material.json`

> 位置只到 JATS 段落 ID。本包没有 PDF 页码，输出中也不存在 PDF 页码声明。

## 图谱规模

| 指标 | 数量 |
|---|---|
| 实体 | 37 |
| 关系 | 33 |
| 数值观测 | 6 |
| 别名合并 | 6 |
| 明确不合并 | 4 |
| 冲突（未解决） | 6 |

## 查询

- **Q-inventory** `answered` — 按篇统计：P1 (10.5555/demo.2023.001): 10 段, 21 实体 (Conclusion=4, Dataset=1, ExternalWork=1, Material=2, Method=8, Metric=2, Researcher=1, Task=2), 15 条关系, 证据覆盖 100%；P2 (10.5555/demo.2024.002): 10 段, 17 实体 (Conclusion=5, Dataset=1, ExternalWork=1, Material=2, Method=7, Metric=1), 14 条关系, 证据覆盖 100%
- **Q-metric_values** `answered` — 共 2 个指标有数值观测；其中 1 个指标在跨篇出现数值差异，已保留为并行记录，未做平均或合并。
- **Q-alias_audit** `answered` — 合并 6 组别名（其中跨篇 3 组，均标注 merge_scope=definition_only）；明确拒绝合并 4 组同名对象；0 组仅列为待定候选，未合并。
- **Q-contradictions** `answered` — 发现 1 条有原文证据的对立结论，均保留为未解决冲突，没有强行合并。

## 不合并与冲突

- 保持分离：`ICSD`（P1, P2）— Dataset is instance-level; the same term in another paper is kept separate
- 保持分离：`Zhang et al.`（P1, P2）— ExternalWork is instance-level; the same term in another paper is kept separate
- 保持分离：`Li6PS5Cl`（P1, P2）— Material is instance-level; the same term in another paper is kept separate
- 保持分离：`Li2S`（P1, P2）— Material is instance-level; the same term in another paper is kept separate
- 冲突：same_name_different_instance · ICSD · kept_separate
- 冲突：same_name_different_instance · Zhang et al. · kept_separate
- 冲突：same_name_different_instance · Li6PS5Cl · kept_separate
- 冲突：same_name_different_instance · Li2S · kept_separate
- 冲突：contradicting_claims · R:cx:d7eac37f · unresolved
- 冲突：value_disagreement · None · unresolved

## 无法判断与未报告

- metric_values：these metrics are mentioned without a reported numeric value in the same sentence

## 自查

- `every_mention_has_span` = True
- `every_relation_has_evidence` = True
- `no_pdf_page_claimed` = True
- `queries_executed` = 4
- `queries_answered` = 4
- `duplicate_paragraphs_dropped` = 20
- `aggregate_files_folded` = 1
