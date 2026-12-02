# 异常清单与处置

技能的原则：**能识别的异常都要变成结构化状态，不要静默跳过，也不要猜。**

## 输入层

| 代码 | 触发条件 | 输出位置 | 处置 |
|---|---|---|---|
| `NO_MATERIAL_FOUND` | 目录下没有任何可读材料 | `result.status=failed` + `reason` | 用 `--input` 指向正确目录；技能会打印搜索过的路径 |
| `FILE_MISSING` | 显式给出的路径不存在 | `warnings[]` | 检查挂载 |
| `FILE_UNREADABLE` | 编码/权限/损坏 | `warnings[]` | 转成 UTF-8 或换格式 |
| `NO_PARAGRAPH` | 文件解析成功但没有段落 | `warnings[]` | 可能是扫描 PDF 或结构不认识；先 `head` 看一眼 |
| `NO_PARAGRAPH_PARSED` | 全部文件都 0 段 | `status=failed` | 同上，需人工介入 |
| `JSONL_BAD_LINE` | 某行不是合法 JSON | `warnings[]`，该行跳过 | 修数据；不影响其余行 |
| `NO_TEXT_EXTRACTOR` | PDF 无文本层且无解析器 | `warnings[]` + 该文件跳过 | 装 `pdftotext`/`pypdf`，或提供带文本层的版本 |

## 结构层

| 现象 | 技能行为 |
|---|---|
| 字段名不认识（如 `body_text`） | 递归嗅探：只要有 id 与 text 就收；仍失败则 0 段并告警 |
| 同一段落出现在多个文件 | 按归一化文本去重，记 `duplicates[]`，保留首次出现的 `paragraph_id` |
| 汇总索引文件没有 DOI/标题 | 若其段落 ≥50% 已被某篇覆盖，折叠进该篇（`folded_files[]`），不产生第三篇论文 |
| 段落 id 缺失 | 生成 `xml-0001` / `L0001` 并标 `position_kind=derived_paragraph` |
| 行内公式被线性化 | 原样使用，不尝试还原上下标；在 `uncertainty.limitations` 中声明 |

## 抽取层

| 现象 | 技能行为 |
|---|---|
| 实体表面找不到对应 span | 丢弃该提及（`_accept_surface` / 切片校验），不写进图谱 |
| 长句被当成实体名 | 超过长度/词数预算即丢弃；结论句单独按 320 字符预算处理 |
| 关系线索是"共现" | 不建边；对比线索无明确对象时记 `undetermined.contrast_cue_without_explicit_target` |
| 比较句被否定（`did not outperform`） | 不建 `outperforms`，记 `undetermined.negated_comparison` |
| 比较句两端解析不到方法 | 记 `undetermined.comparison_without_resolvable_operands` |
| 指标无数值 | 保留指标节点，数值留空；`uncertainty.not_reported` 列出 |
| 缩写无定义 | 不建节点（除非同篇有定义或反复出现且后接方法头名词） |

## 图谱层

| 现象 | 技能行为 |
|---|---|
| 同名不同实例 | `distinct_from` 边 + `conflicts[kind=same_name_different_instance]`，`resolution=kept_separate` |
| 同一关系出现不同数值 | 两条边并存 + `conflicts[kind=value_disagreement]`，`resolution=unresolved` |
| 跨篇指标数值不同 | `divergences[]` 并列展示，注明"不可合并" |
| 增量加入论文时 ID 冲突 | 派生新 ID（追加内容哈希），并在 `update_log.id_stability.removed` 中确认无删除 |
| 增量后旧节点消失 | `id_stability.removed` 非空 → 视为缺陷，报告里必须标红 |

## 校验层

| 代码 | 含义 | 级别 |
|---|---|---|
| `V1_PARAGRAPH_NOT_IN_INDEX` | 段落文本未提供给校验器 | 告警 |
| `V2_NO_SPAN` / `V2_SPAN_MISMATCH` | 提及没有 span 或切片不一致 | 错误 |
| `V3_QUOTE_NOT_FOUND` | 引文不在所引段落里 | 错误 |
| `V3_EDGE_QUOTE_NOT_FOUND` | 边证据引文对不上 | 错误 |
| `V4_SURFACE_NOT_IN_QUOTE` | 实体名不在自己的引文里 | 告警 |
| `V5_EVIDENCE_TYPE` | 证据类型不在枚举内 | 错误 |
| `V5_CITED_WITHOUT_ATTRIBUTION` | 转述但没有归属 | 错误 |
| `V6_UNKNOWN_SUBJECT` / `V6_UNKNOWN_OBJECT` | 边的端点不存在（悬空 ID） | 错误 |
| `V6_EDGE_WITHOUT_EVIDENCE` | 断言型关系没有证据 | 错误 |
| `V7_CLAIMS_PDF_PAGE` | 记录声称 PDF 页码 | 错误 |

`--strict` 下任一错误使退出码非 0；`run_case.py` 会把错误数写进 `status_reasons`，
并把状态降为 `partial`。

## 拒绝做的事

- 不修补缺失的段落文本（那是伪造）。
- 不用"领域常识"补实体（那是幻觉）。
- 不在 PDF 抽不出文本时编造引文（那是学术不端）。
