# Olist Commerce Analytics

> 从 10 万笔巴西电商订单出发，走完一条**可复现的分析闭环**：
> SQL 指标层 → 数据质量 → 因果推断（PSM）→ A/B 实验设计 → Streamlit 看板。
> 重点不在"画了多少图"，而在**每个结论都标了口径、做了稳健性检验、敢报不确定性**。

数据集：[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)（2016–2018，约 10 万订单，9 张表）。

![看板总览：KPI、月度 GMV、品类、各州配送、cohort 留存、因果面板](docs/dashboard.png)

---

## 这个仓库在回答什么

一句话业务问题：**迟到的配送，到底有没有"导致"更差的评分？还是只是因为远途/重货的订单本来就既容易迟到、又容易被打低分？**

这是一个典型的"相关 ≠ 因果"陷阱。直接 `GROUP BY is_late` 比较评分会高估迟到的伤害，因为迟到订单在距离、运费、品类上系统性地不同。仓库用**倾向得分匹配（PSM）**把这些混淆变量配平后再估计迟到对评分的**平均处理效应（ATT）**，并用**balance 诊断 + 敏感性分析**说明结论有多稳。

然后把观察性结论接到一个**A/B 实验设计**上（对高风险订单做延迟预警/补偿，能挽回多少评分），跑通"观察 → 假设 → 实验设计"的完整业务闭环。

## 分析闭环（8 步）

| 阶段 | 交付物 | 评测口径（差异化所在） |
|------|--------|------------------------|
| 0 数据获取 | `src/data_download.py` 一键拉取 | 校验 9 张表行数、主键唯一性 |
| 1 SQL 指标层 | `sql/10_metrics_core.sql` 等 | 指标定义写死在 SQL，重跑同数 |
| 2 数据质量 | `tests/` 校验 | 缺失率、重复键、时间逻辑（送达 ≥ 下单）|
| 3 EDA | `notebooks/01_eda.ipynb` | — |
| 4 因果（PSM）| `src/causal_psm.py` | SMD<0.1 配平 + Rosenbaum/E-value 敏感性 |
| 5 A/B 设计 | `src/ab_design.py` | 功效分析、MDE、样本量、护栏指标 |
| 6 看板 | `app/streamlit_app.py` | 指标可下钻，口径可见 |
| 7 严谨性层 | `src/eval/` | 把"测量纪律"做成代码：balance / 敏感性 / 安慰剂检验 |

## 数据

```bash
python src/data_download.py        # 拉到 data/raw/（已 gitignore）
python src/build_db.py             # CSV → data/olist.duckdb
```

## 复现

```bash
uv venv && source .venv/bin/activate
uv pip install -r requirements.txt
python src/data_download.py && python src/build_db.py
duckdb data/olist.duckdb < sql/10_metrics_core.sql   # 核心指标
```

## 结构

```
sql/      指标与分析查询（定义即代码）
src/      下载、建库、因果、A/B 设计
src/eval/ 严谨性层：balance 诊断 / 敏感性分析
app/      Streamlit 看板
reports/  结论文档（数字标 [实测]，不预填）
tests/    指标与数据质量校验
```

## 状态

- [x] 阶段 0 数据获取 + 建库
- [x] 阶段 1 核心指标层（GMV / AOV / 复购 / 配送 SLA / 评分）
- [x] 阶段 2 数据质量校验（pytest 24 passed；抓到 review_id 非真主键 caveat）
- [x] 阶段 3 EDA + cohort 留存（month-1 ~0.2–0.4%，自洽于 3% 复购）
- [x] 阶段 4 因果（PSM：迟到→评分 ATT −1.73★；AUC 0.74、max|SMD| 0.04、E-value 6.3）+ 严谨性层
- [x] 阶段 5 A/B 设计（功效分析用真实 sd=1.435；MDE 0.15–0.20★ → 8.5–15 周）
- [x] 阶段 6 Streamlit 看板（KPI / GMV / 品类 / 各州 / cohort / 因果面板）

> 所有对外报告中的关键数字以 `[实测]` 标注，跑出来才填，不预设结论。
