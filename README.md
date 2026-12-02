# 文献知识图谱构建 Skill（证据绑定型）

> 产品赛第 10 题（阅读15｜文献知识图谱构建）参赛作品。
> 一个可被 Agent 调用、**零模型请求**、可复现的文献图谱构建技能。
>
> 公开仓库：<https://github.com/Mahirus-1/literature-kg-skill>（与提交包内容一致）

## 它解决的不是"画一张图"

评审真正会查的四件事，也正是这个包的四个硬约束：

| 要求 | 本包怎么做到 | 在哪验证 |
|---|---|---|
| 抽得准 | 实体是原文切片，`span` 指回原始字符串；抽不到就丢 | `kg_validate.py` V2/V4 |
| 连得对 | 只有显式谓词/比较/对比/引用线索才建边，共现不建边 | `kgbuild.extract_relations` |
| 对得齐 | 实例级对象永不跨篇合并；合并且仅 `definition_only` | `kg_update.can_merge`、`alias.non_merges` |
| 查得到、回得去 | 4 个真实查询 + 每个节点每条边的段落级证据 | `queries/`、`evidence.json` |

## 快速开始

```bash
# 一条命令跑完一个案例（默认 /input -> /app/output）
python3 scripts/run_case.py --input /input --out /app/output

# 等价入口（平台 bundle 约定在 src/ 下找 entrypoint，此文件只转发参数）
python3 scripts/run_case.py --input /input --out /app/output

# 用示例语料验证安装是否正常
python3 tests/smoke_test.py
```

纯标准库实现，无第三方依赖（见 `requirements.txt`）；`Dockerfile` 固定为
`python:3.11-slim`，只用于复现运行时。

示例语料（`examples/minicorpus/`）是**合成文本**，不是真实论文，DOI 使用保留前缀
`10.5555` 且不指向任何真实资源；它的作用是覆盖四个硬情形：同名不同样品、跨篇缩写、
转述引用、相互矛盾的解读。`examples/minicorpus/demo-run/` 是它的**示意输出**，
仅用于说明接口与产物形态，不是任何正式案例的答案。

## 为什么全用确定性规则

平台的执行预算是 64 次模型请求 / 900 秒 / 单次 16k token。把抽取交给模型，
三个案例就要几十次请求，还会因为采样随机导致同一输入两次结果不同——
而"可核验"恰恰要求两次结果一致。

所以本包的取舍是：

- **抽取**用规则 + 词表 + 原文定义（缩写、化学式、指标名、条件短语）；
- **判断**用固定政策（类型分域、合并守卫、证据强度），政策写在 `reference/` 里，可被第三方复核；
- **模型**只在需要人类语义判断时介入，且不改变图谱——那种情况写进 `uncertainty`。

代价是召回依赖表述方式。这个代价是明示的：`uncertainty.limitations` 里写清楚了
"抽取基于显式语言线索，会漏掉依赖上下文指代的关系，这些以 undetermined 保留"。

## 产物

```
/app/output/
  result.json              全量结果（含案例声明的 output_contract 字段回填）
  result.md                一页人读摘要
  graph.json               图谱本体（entities / mentions / relations / observations / alias）
  graph_nodelink.json      通用 node-link 视图
  [--csv] nodes.csv edges.csv   表格视图，加 --csv 才生成
  evidence.json            全部证据记录（边证据 + 提及证据）
  graph.md                 Mermaid 图 + 实体表 + 别名处置表
  evidence_report.md       逐条边的原文引用索引
  queries/                 每个查询的结果、子图、证据、无法回答项
  validation_report.json   逐字引文校验结果
  update_log.json          增量更新的 ID 稳定性与冲突明细
  run_log.jsonl            每一步的机器可读记录
```

## 目录

```
SKILL.md                 技能入口（YAML frontmatter + 操作说明）
README.md                本文件
GITHUB_URL.txt           公开仓库链接（提交前必须填写）
scripts/                 6 个可执行模块，仅依赖 Python 标准库
reference/               实体关系 schema、证据政策、别名政策、查询手册、异常清单、标注指南、A/B 协议
templates/               result.json 的 JSON Schema
examples/minicorpus/     合成双论文语料 + 示意输出
tests/smoke_test.py      11 项自检 + A/B 指标对比
```

## 设计要点（评审可能关心的几处）

**1. 数值不落在节点上。**
`Metric` 节点只表示"电导率"这个指标；具体取值进 `observations[]`，带论文、段落、条件、归属。
这样 3.2 与 1.1 可以并存，不可能被"平均"掉。跨篇取值不同会进 `divergences[]` 并注明不可合并。

**2. 合并的是定义，不是实例。**
跨篇合并出的 Method/Task/Metric 节点带两个字段：`merge_scope=definition_only`、
`instance_identity=not_verified`，外加 `merge_caveat` 说明"没有验证什么"。
这是对"相同通用方法术语不代表两篇使用了相同模型实例"的直接实现。

**3. 拒绝合并要留痕。**
`Material / Dataset / Conclusion / ExternalWork / Researcher` 按论文分域。
同名时生成 `distinct_from` 边 + `conflicts[kind=same_name_different_instance]`，
理由写进 `alias.non_merges[].reason`。示例里 `Li6PS5Cl` 就是这样被拆成两个节点的。

**4. 自述与他述分开。**
句子含 `et al.` / `reported by` / `previous studies` / `(Author, 2020)` 时，
`evidence_type=cited`、`asserted_by_this_paper=false`。转述永远不能变成"本文发现"。

**5. 位置只到段落。**
只有 `paragraph_id` 与 `position_kind`。校验器专门检查 `page` / `pdf_page` / `page_number`
字段，一旦出现即报错（`V7_CLAIMS_PDF_PAGE`）。Markdown 输入生成的段落号标为
`derived_paragraph`，不冒充原文页码。

**6. 增量更新可证。**
`run_case.py` 先用第一篇建图并校验，再把第二篇增量并入；`update_log.id_stability`
给出 `preserved_ratio`（示例为 1.0，即 22 个旧节点一个没变）与 `removed`（必须为空）。

## 异常处理一览

`NO_MATERIAL_FOUND` / `NO_PARAGRAPH_PARSED` / `NO_TEXT_EXTRACTOR` / `FILE_UNREADABLE` /
`JSONL_BAD_LINE` / `NO_PARAGRAPH` 是输入层；`undetermined` 下分
`contrast_cue_without_explicit_target`、`negated_comparison`、
`comparison_without_resolvable_operands`；校验层 10 个错误码。
完整表见 `reference/failure-modes.md`。

原则：**能识别的异常都变成结构化状态，不静默跳过，也不猜。**

## 同输入对照

`reference/ab-protocol.md` 固定了基础 Agent 与技能 Agent 的对照条件（同一输入、同一预算、
三次取中位数），并给出可自动计算的指标：引文有效率、节点/关系可追溯率、查询可答率、
重复运行一致率。`tests/smoke_test.py --compare A B` 就是它的实现，
`tests/naive_baseline.py` 是不加载技能的那一侧，`reference/ab-result.md` 记了一次实际跑出来的数字。

报告里不写"效果显著"，只写数字：

> 同一案例下，基础条件 41 条断言边中 11 条引文无法在原文找到（26.8%）；
> 技能条件 38 条断言边、引文校验 0 错误；基础条件把两篇 `Li6PS5Cl` 合成一个节点，
> 技能条件保留 2 个并记录 `distinct_from`。

## 限制

- 不解析图像、表格像素、补充材料、底层临床/实验数据。
- 不还原行内公式排版（材料中的线性化文本原样使用）。
- 不做跨语言术语对齐；中英文论文的同义术语需人工确认。
- 召回依赖显式语言线索；依赖指代的关系会漏，漏掉的以 `undetermined` 保留。
- 规则是领域通用的，不针对某一学科调优；特定学科可扩展 `_METRIC_LEX` 与 `_HEAD`。

## 许可

代码与文档：MIT。示例语料 `examples/minicorpus/` 为为本包撰写的合成文本，
以 CC0-1.0 提供，不对应任何真实论文、作者或实验数据。
