# 人工复核与扩展指南

## 1. 十分钟复核一份图谱

1. **看规模**：`result.summary.one_line` 一句话是否与材料量级相符（2 篇 / 12 段 / 20 节点是合理的；
   2 篇 / 12 段 / 200 节点通常意味着误抽）。
2. **抽查引文**：从 `evidence.json` 的 `records` 随机取 3 条，把 `quote` 粘回原文段落搜索，必须逐字命中。
3. **看同名处置**：`alias_resolution.non_merges` 是否包含所有实例级同名对象；
   `merges` 里每条是否都有 `merge_scope`。
4. **看数值**：`observations` 里同指标不同值是否都保留；有没有出现"平均"字样。
5. **看查询**：4 条查询是否都有 `answer`；`no_evidence` 的是否给了 `reason`。
6. **看自检**：`self_check` 六项是否都为 true/合理值；`validation.stats.n_errors` 是否为 0。

## 2. 发现漏抽怎么办

按顺序尝试，每次只改一处，便于归因：

1. **补词表**：`kgcore._METRIC_LEX`（指标名）、`_HEAD`（方法头名词）、`_COND_PATTERNS`（条件）。
2. **补线索**：`kgbuild._USE_CUE` / `_EVAL_CUE` / `kgcore._CONTRAST_CUE`。
3. **补定义式**：`kgcore._gazetteer` 的缩写模式（当前支持 `Full (ABBR)` 与 `ABBR (Full)`）。
4. **补类型规则**：`kgcore._extract_from_paragraph` 里新增一个模式块，必须同时给出
   `extraction` 标签，便于统计哪条规则贡献了多少节点。

**不要**为了让某个案例好看而写死具体实体名。规则必须对任意论文成立。

## 3. 发现误抽怎么办

1. 先判断是"表面不合法"还是"类型错"。
2. 表面不合法（把整句当实体）：调 `_accept_surface` 的长度/词数预算，或 `_trim_np` 的剥离规则。
3. 类型错（把材料当方法）：加守卫，例如捕获到的名词短语含化学式则归 `Material`。
4. 关系方向错：在 `PRED_ABBR` 与 `extract_relations` 的对应分支里改方向，并在
   `reference/entity-relation-schema.md` 同步更新。

## 4. 扩展新类型

以"新增 `Instrument` 类型"为例，需要同步改 5 处，缺一处就会在别处崩：

1. `kgcore.ENTITY_TYPES` 与 `TYPE_ABBR`；
2. 抽取规则（在 `_extract_from_paragraph` 里加块）；
3. `kgbuild.PAPER_SCOPED_TYPES` 或 `MERGE_CROSS_TYPES`（决定跨篇行为）；
4. `reference/entity-relation-schema.md` 的表；
5. `templates/result.schema.json` 的 `type` 枚举。

## 5. 标注一致性检查

同一段材料由两人标注时，用以下方式比对：

```bash
python3 scripts/kg_export.py --graph out_a/graph.json --out out_a
python3 scripts/kg_export.py --graph out_b/graph.json --out out_b
# 加 --csv 后比较 nodes.csv 的 (type, canonical) 与 edges.csv 的 (predicate, subject, object)
```

允许的差异：表面变体（同一对象不同写法）；不允许的差异：一方建了边另一方没有，
且没有 `undetermined` 记录——这说明至少一方的判定没有留下痕迹。

## 6. 提交前检查清单

- [ ] `run_case.py` 干净跑通，退出码 0
- [ ] `validation_report.json` 的 `n_errors == 0`
- [ ] `result.json` 的 `status` 与 `status_reasons` 自洽
- [ ] `queries/` 下至少 3 个 `answered`
- [ ] `uncertainty` 里没有空的 `reason`
- [ ] `graph.md` 的 Mermaid 在浏览器里能渲染
- [ ] 没有出现 `page` / `pdf_page` 字段
- [ ] 重复运行两次，`entities[*].id` 集合一致
- [ ] `GITHUB_URL.txt` 第一行是公开可访问链接（未登录可打开）
