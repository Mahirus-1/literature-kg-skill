# 证据政策

图谱的价值不在"看起来像知识图谱"，而在于**任何一条边都能被第三个人在原文里逐字找到**。
本文件定义什么算证据、强度如何、什么禁止入图。

## 1. 三段式证据

每条证据必须同时具备：

1. `paper_id`：哪篇材料；
2. `paragraph_id`：哪一段（JATS `p` 的 id，或显式标注的派生段落）；
3. `quote`：该段落里的**逐字**片段，长度以能自证语义为准，上限 320 字符。

校验器（`kg_validate.py`）对每条提及和每条边证据重做两件事：

- `text[span[0]:span[1]] == surface`（提及）；
- `normalize(quote) in normalize(paragraph_text)`（引用）。

`normalize` 只做 NFKC、空白折叠、破折号与引号统一。失败即 `V3_QUOTE_NOT_FOUND`，
在 `--strict` 下使运行失败。这不是提示，是硬门槛。

## 2. 证据强度（`evidence_type`）

| 取值 | 含义 | `asserted_by_this_paper` | 用法 |
|---|---|---|---|
| `direct` | 本文自己下的断言，句中有明确谓词 | true | 可作为本文结论使用 |
| `cited` | 转述他人工作（`et al.`、`reported by`、`previous studies`、`(Author, 2020)`） | **false** | 只能作为"某文曾报告"，不能算作本文发现 |
| `speculative` | 句中有 `may / might / could / suggest / hypothesise` 等语气 | true（但弱） | 置信度上限 0.5，报告中应标注"推测" |
| `tabulated` | 来自表格标题或表行 | true | 需同时给出表格 caption 的段落 ID |
| `policy` | 由别名政策生成（`distinct_from`） | true | 无原文引文，`evidence=[]`，理由在 `note` |
| `undetermined` | 线索存在但无法确定（`same_as_candidate`、否定比较） | false | 必须进 `uncertainty.undetermined` |

判定顺序：先看引用线索（`_CITE_CUE`），再看语气线索（`_HEDGE_CUE`），都不是才是 `direct`。
这个顺序保证"转述"不会被误记成"本文结论"。

## 3. 什么不构成关系证据

- **同段共现**：同一段里出现 A 和 B，不等于 A 使用了 B。
- **同句共现但无谓词**：`"Li6PS5Cl and EIS were studied"` 不产生 `prepared_by`。
- **上下文指代**：`"this method"`、`"the same protocol"` 不跨句回填主语；宁可记为 `undetermined`。
- **常识补全**：`EIS` 是电化学方法，但若材料里没有定义，就不建 `Method` 节点。
- **领域标签推断**：不能因为论文属于某领域，就往里塞该领域的典型材料或指标。

## 4. 条件必须跟着数值走

`observations[].conditions` 从同句抽取，类型包括：

| 类型 | 例 |
|---|---|
| `sample_size` | `n = 2431`、`128 patients` |
| `condition` | `at 25 C`、`at 0.5 MPa` |
| `ph` | `pH 7.4` |
| `setting` | `in vitro`、`in vivo` |
| `population` | `in the ICU cohort` |
| `duration` | `after 30 days` |
| `batch` | `lot 21-044` |

跨篇数值比较时，若条件不同，`divergences` 只做并列展示并写明"不可合并"，
**不计算均值、不做差值、不给出"平均而言"的结论**。

## 5. 位置诚实

- 位置字段只有 `paragraph_id` 与 `position_kind ∈ {jats_paragraph_id, derived_paragraph, metadata}`。
- 若材料本身没有页码，输出中不得出现 `page` / `pdf_page` / `page_number` 字段；
  校验器专门检查这一点（`V7_CLAIMS_PDF_PAGE`）。
- Markdown/TXT 输入的段落 ID 是技能生成的（`L0001`），必须标 `derived_paragraph`，
  不能被当成原文页码或原文段落号。

## 6. 一条边的最小合格样例

```json
{
  "predicate": "prepared_by",
  "subject": "E:MA:li6ps5cl@P1",
  "object": "E:ME:two-step-sintering-protocol",
  "evidence_type": "direct",
  "evidence": [{
    "paper_id": "P1",
    "paragraph_id": "p-001",
    "quote": "Here we report argyrodite Li6PS5Cl (LPSC) pellets prepared by a two-step sintering protocol (TSSP)."
  }]
}
```

读法：P1 第 p-001 段逐字这么写，所以这个样品是用这个方法制备的。任何人打开 P1 的 p-001 都能核对。
