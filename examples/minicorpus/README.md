# 示例语料（合成）

**这不是真实论文。** 两篇文本是为本包撰写的合成材料，DOI 使用保留前缀 `10.5555`
（不解析到任何真实资源），许可以 CC0-1.0 提供。它们不对应任何真实作者、样品或实验数据。

存在的原因只有一个：任务要求"至少一组输入、调用方式和示意输出"，而正式案例由平台提供。
用合成语料可以让接口、字段和失败处置都可被检查，同时不伪造任何科学结论。

## 覆盖的四个硬情形

| 情形 | 材料中的体现 | 期望行为 |
|---|---|---|
| 同名不同样品 | 两篇都用 `Li6PS5Cl`，一篇是自制粉末、一篇是商用粉末 lot 21-044 | 不合并，生成 `distinct_from` + 冲突记录 |
| 跨篇缩写 | `EIS`、`XRD` 在 P1 定义，P2 直接使用 | 合并为一个 Method 节点，`definition_only` |
| 转述引用 | P2「Zhang et al. reported ...」 | `evidence_type=cited`，不算 P2 的发现 |
| 相互矛盾的解读 | P2「However, our impedance analysis ... contradicts ...」 | `contradicts` 边 + 未解决冲突 |

## 文件

| 文件 | 作用 |
|---|---|
| `case.json` | 案例标识、任务说明、`output_contract`（用于检验字段回填） |
| `task.md` | 任务要求（与正式案例的结构一致） |
| `corpus-manifest.json` | DOI、作者、来源哈希、许可证 |
| `primary-material.json` | 论文 1（根 DOI/标题/作者只属于它） |
| `secondary-material.json` | 论文 2 |
| `material.json` | 两篇段落的汇总索引（重复视图，应被折叠而非产生第三篇论文） |
| `demo-run/` | **示意输出**，由本包在同一语料上实际运行产生，不是正式案例答案 |

## 运行

```bash
python3 ../../scripts/run_case.py --input . --out /tmp/demo_out
```

`demo-run/` 与本次运行结果的差异应当只有 `generated_at` 等时间戳字段。
