# 查询手册

## 4 个预置查询（`--preset all` 会全部执行并各自落盘）

| ID | 问题 | 输出要点 |
|---|---|---|
| `Q-inventory` | 每篇论文抽到了什么，证据覆盖如何 | 按篇统计实体/关系数、带引文比例、缺失类型 |
| `Q-metric_values` | 同一指标报告了哪些数值 | 数值按论文与条件并列；跨篇差异进 `divergences` |
| `Q-alias_audit` | 哪些名称合并了、哪些必须分开 | 每条合并给 `merge_scope` 与理由；每条非合并给拒绝理由 |
| `Q-contradictions` | 有没有带证据的对立结论 | 有则列边；没有则明确说"未发现≠一致" |

每个查询返回：

```json
{
  "query_id": "Q-metric_values",
  "status": "answered | no_evidence",
  "answer": "人类可读结论",
  "detail": {...},
  "subgraph": {"nodes": ["E:..."], "edges": ["R:..."]},
  "evidence": [{"paper_id": "P1", "paragraph_id": "p-001", "quote": "..."}],
  "unanswerable": [{"question": "...", "reason": "..."}]
}
```

## 自由查询

```bash
python3 scripts/kg_query.py --graph out/graph.json --q "type:Metric conductivity"
python3 scripts/kg_query.py --graph out/graph.json --q "predicate:measures"
python3 scripts/kg_query.py --graph out/graph.json --q "paper:P2"
python3 scripts/kg_query.py --graph out/graph.json --q "Li6PS5Cl"
```

支持的过滤器：

| 过滤器 | 作用 |
|---|---|
| `type:` | 实体类型，如 `Method` / `Metric` / `Material` |
| `paper:` | 论文 ID，如 `P1` |
| `predicate:` | 关系谓词，只保留该谓词涉及的两端 |
| 其余文本 | 实体名匹配：完全相等 > 子串 > 词集重叠 |

返回 `matched`（带匹配分数）、`nodes`、`edges`、`evidence`、`subgraph`。

## 状态语义

- `answered`：至少有一个实体/边命中，且证据非空。
- `no_evidence`：没有命中。此时返回 `near_misses` 与 `suggestion`，**不生成推测性答案**。
  这是刻意设计：图谱能回答"我不知道"，比编一个答案有用。

## 常见改写

| 想问 | 怎么写 |
|---|---|
| 某个材料在哪些段出现 | `--q "Li6PS5Cl"`，看 `evidence` |
| 哪些方法测过某个指标 | `--q "predicate:measures"`，再看 `edges` 的 subject |
| 两篇是不是用了同一个数据集 | `--q "type:Dataset"`；若出现两个 `@P1`/`@P2` 后缀节点，就是没合并 |
| 某篇论文的结论 | `--q "paper:P2" type:Conclusion` |
| 有没有矛盾 | `--preset contradictions`，注意读它的 `unanswerable` |

## 结果怎么读

1. 先看 `status`：`no_evidence` 就不要引用 `answer` 之外的内容。
2. 再看 `evidence`：每条都要能回到 `paper_id + paragraph_id`。
3. 数值类结论必须同时看 `conditions`：没有条件的数值不能和别的数值比。
4. `subgraph.edges` 里若出现 `undetermined: true`，说明这条边只是候选，不能当结论用。
