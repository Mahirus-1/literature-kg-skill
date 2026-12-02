---
name: weekly-skill
description: Build an evidence-bound literature knowledge graph from the paper material a case supplies (JSON / JSONL / JATS XML / Markdown / extracted PDF text). Extracts entities and relations with verbatim quotes and paragraph ids, resolves aliases under an explicit merge policy that never merges a material sample or dataset across papers by name, answers real queries with their evidence, and adds a paper incrementally without renumbering existing nodes. Use when the task mentions 文献知识图谱 / knowledge graph construction / entity-relation extraction from papers / 证据绑定 / 实体对齐 / 跨篇合并 / nanopublication-style claims with provenance.
---

# 文献知识图谱构建（证据绑定型）

## 这个技能产出什么

一次调用，把一个案例目录里的论文材料变成**可复核**的图谱：

- 节点与边都带 `paper_id` + `paragraph_id` + 原文短引（逐字切片，带字符偏移）；
- 跨篇同名对象按固定政策合并或**明确拒绝合并**，并写下理由；
- 至少 4 个查询真实执行，给出结果子图、支撑证据、以及"查不到"的部分；
- 增量加入论文时既有节点编号不变，新增、合并、冲突分别记账；
- 输出 `result.json`（含案例声明的全部字段）+ 人可读的 `result.md`、`graph.md`、`evidence_report.md`。

没有任何一步依赖模型补全：抽不到就写进 `uncertainty`，不猜。

## 怎么跑

```bash
python3 scripts/run_case.py --input /input --out /app/output
```

就这一条。默认参数已经对应平台约定（输入 `/input`，输出 `/app/output`）。

分步运行（调试或只做其中一段时）：

```bash
python3 scripts/kgbuild.py   --input /input --out /app/output                 # 建图
python3 scripts/kgbuild.py   --input /input --out /app/output --only P1       # 只建第一篇（增量基线）
python3 scripts/kg_update.py --base /app/output/graph_base.json \
                             --add /input/secondary-material.json --out /app/output
python3 scripts/kg_validate.py --graph /app/output/graph.json --corpus /input --strict
python3 scripts/kg_query.py  --graph /app/output/graph.json --preset all --out /app/output/queries
python3 scripts/kg_export.py --graph /app/output/graph.json --out /app/output
```

## 接受的输入

`scripts/kgbuild.py:material_files()` 按固定顺序找文件，**不靠文件名猜内容**：

| 优先级 | 文件名 | 说明 |
|---|---|---|
| 1 | `primary-material.json` | 第一篇论文（根 DOI/标题/作者只属于它） |
| 2 | `secondary-material.json` | 新增论文 |
| 3 | `material.json` | 段落汇总索引；若段落与已有论文重复，会被识别为重复视图并折叠，不产生第三篇论文 |
| — | `corpus-manifest.json` | 只作元数据，不当作正文 |

解析器是**结构嗅探**的，不绑定字段名：递归找"有 id 且有 text"的对象，键名接受
`paragraph_id / paragraphId / pid / id / uid`、`text / content / paragraph / body / raw` 等常见写法；
也支持 JATS XML（`<p id="...">`，位置即 `paragraph_id`）、Markdown/TXT（按空行切段，位置标为
`derived_paragraph`）、PDF（有 `pdftotext` 或 `pypdf` 时抽文本，否则明确报 `NO_TEXT_EXTRACTOR`，
不猜内容）。

## 六条硬规则（运行时会自检，违反了会写进 `validation_report.json`）

1. **实体必须字面出现**。`surface` 是原文切片，`span` 指向原始段落字符串。抽不到就丢弃，不用常识补。
2. **关系必须有线索**。只有同句出现动词/比较词/对比词/引用标记才建边；仅共现不建边，记为 `undetermined`。
3. **区分自述与他述**。句中出现 `et al.`、`reported by`、`previous studies` 等，`evidence_type=cited`，
   `asserted_by_this_paper=false`，并保留 `attribution`。
4. **实例级对象不跨篇合并**。`Material / Dataset / Conclusion / ExternalWork / Researcher` 按论文分域；
   同名只说明用词相同，不说明是同一样品/队列/数据集。
5. **数值不合并**。同一指标在不同论文或不同条件下取值不同，保留为并行 `observations` 与 `divergences`，
   绝不取平均、绝不覆盖。
6. **不伪造位置**。位置只有 `paragraph_id`（JATS 段落 ID）或显式标注的 `derived_paragraph`；
   输出中不存在任何 `pdf_page` 字段，也不把自建序号称作原 PDF 页码。

## 输出文件

| 文件 | 内容 |
|---|---|
| `result.json` | 全量结果：`case_id`/`status`/`entities`/`relations`/`observations`/`queries`/`alias_resolution`/`incremental_update`/`uncertainty`/`change_records`/`contract_echo`/`self_check` |
| `graph.json` | 图谱本体（节点、边、提及、观测、别名、冲突） |
| `graph_nodelink.json` | 通用 node-link 视图，可直接喂给图可视化 |
| `evidence.json` | 全部证据记录（边证据 + 提及证据），逐条可回查 |
| `graph.md` | Mermaid 图 + 实体表 + 别名处置表，浏览器可读 |
| `evidence_report.md` | 逐条边的原文引用索引 |
| `queries/*.json` + `queries/queries.md` | 每个查询的结果、子图、证据、无法回答项 |
| `validation_report.json` | 逐字引文校验的错误与告警 |
| `update_log.json` | 增量更新的 ID 稳定性、新增/合并/分离/冲突明细 |
| `result.md` | 一页人读摘要 |
| `run_log.jsonl` | 每一步的机器可读记录 |

## Agent 拿到一个案例时的动作清单

1. `ls /input`，读 `case.json` 与 `task.md`，先确认：几篇材料、有没有显式 `output_contract`、有没有声明位置规则。
2. 跑 `run_case.py`（一条命令，0 次模型请求）。
3. 读 `result.json` 的 `status` 与 `status_reasons`：
   - `success`：交给评审；
   - `partial`：看原因（校验错误 / 查询不足 / 只有一篇论文），按下面"失败处理"补救；
   - `failed`：`reason` 字段给出机器可读原因（`NO_MATERIAL_FOUND` / `NO_PARAGRAPH_PARSED` / `NO_TEXT_EXTRACTOR`）。
4. 抽查 3 条边：拿 `evidence.json` 里 `records[].quote` 回原文段落 `grep`，确认逐字一致。
5. 只有需要人工判断时才动模型：例如两篇论文是否用了"同一批样品"这类材料里没写明的事——这类问题**不要**改图谱，
   让它留在 `uncertainty.conflicts` / `alias_resolution.non_merges` 里。

## 失败处理

| 现象 | 技能的行为 | 人工接管方式 |
|---|---|---|
| 目录里没有材料文件 | `status=failed`，`reason=NO_MATERIAL_FOUND`，列出搜索路径 | 用 `--input` 指向真正含 `primary-material.json` 的目录 |
| 文件解析出 0 段 | `status=failed`，`reason=NO_PARAGRAPH_PARSED` + `warnings` | 检查是否为扫描版 PDF；换 `pdftotext -layout` 或提供 XML/JSON |
| PDF 无文本层 | `RuntimeError: NO_TEXT_EXTRACTOR` 写入 `warnings`，不编造文本 | 安装 `pdftotext`，或提供带文本层的版本 |
| 同名不同实例 | 生成 `distinct_from` 边 + `conflict{kind:same_name_different_instance}` | 若原文明确说是同一批样品，手工在 `alias.merges` 补一条并写明依据 |
| 关系数值互相矛盾 | 两条边都保留，`conflict{kind:value_disagreement}`，`resolution=unresolved` | 不要合并；在报告中分别引用各自的段落 |
| 查询无结果 | `status=no_evidence`，给出 `near_misses` 与查询改写建议 | 换 `type:`/`paper:`/`predicate:` 过滤，或用自由文本查实体名 |
| 只有一篇论文 | `status=partial`，`reason` 说明跨篇对齐未验证 | 属于案例限制，不是技能失败；报告中如实说明 |

完整清单见 `reference/failure-modes.md`。

## 什么时候不要用它

- 需要读懂图表像素、补充材料、原始临床/实验数据表——本技能只处理文本段落，会明确写"未解析"。
- 论文是扫描件且没有 OCR——请先做 OCR，技能不会替你猜。
- 需要"综述式总结"——它给的是可回溯的节点与边，不是流畅的段落。

## 目录

```
SKILL.md                      本文件
README.md                     包说明、复现步骤、同输入对照协议
GITHUB_URL.txt                公开仓库链接
scripts/
  kgcore.py                   装载（结构嗅探/JATS/PDF）、实体与关系抽取
  kgbuild.py                  别名归一、建图、finalize（冲突/分歧/统计）
  kg_update.py                增量加入论文，ID 稳定性
  kg_validate.py              逐字引文硬校验
  kg_query.py                 查询引擎与 4 个预置查询
  kg_export.py                json 导出 / mermaid / 证据索引（--csv 另出表格）
  run_case.py                 一条命令跑完
reference/
  entity-relation-schema.md   实体与关系类型、方向、适用条件
  evidence-policy.md          什么算证据、证据强度、自述与他述
  alias-policy.md             合并/不合并规则与阈值
  query-cookbook.md           查询写法与结果解读
  failure-modes.md            异常清单与处置
  annotation-guide.md         人工复核与扩展标注指南
  ab-protocol.md              同输入对照（基础 Agent vs 本技能）执行协议
templates/
  result.schema.json          result.json 的 JSON Schema
examples/minicorpus/          合成双论文示例（明确标注为示例，非真实论文）
tests/smoke_test.py           一条命令自检（校验、确定性、ID 稳定性）
```
