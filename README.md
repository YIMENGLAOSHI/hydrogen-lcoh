# hydrogen-lcoh — 绿氢电解槽 LCOH 统一测算器（garden-feasibility 11 号执行线）

> [!NOTE]
> **📌 仓库状态** · 🟢 活跃 · `Python` · 最近推送 2026-12-24 · 提交历史见 [commits](https://github.com/YIMENGLAOSHI/hydrogen-lcoh/commits/main) · **research-os 方法与执行线**
> 🏠 [账户主页](https://github.com/YIMENGLAOSHI) ｜ 🗂 [全目录 garden-index](https://github.com/YIMENGLAOSHI/garden-index) ｜ 📜 [运营登记 garden-registry](https://github.com/YIMENGLAOSHI/garden-registry)

开源、零第三方依赖（Python 3.8+）、改假设即可重算的 LCOH 模型 +
公开主张台账审计器。预注册判据冻结在代码里，跑分即结论。

## 一键复现

```
python tools/electrolyzer_lcoh.py --scene all   # J1-J3 测量链
python tools/claims_audit.py                   # J4-J6 台账审计
python -m unittest discover tests              # 10 tests
```

## 核心结论（详见 docs/RESULTS.md）

- **J1 FAIL（真结果）**：「PEM 成本 3–4 倍时 LCOH 持平」在统一模型 + 公开参数下
  被证伪——3 倍 CAPEX 下交叉点 ≈$0.7/kWh，现实电价区间碱式全程更便宜。
- **反解**：持平窗口 [$0.06,$0.08]/kWh 要求 PEM CAPEX ≤ **1.2 倍**碱式。
- **4.2 vs 4.0 kWh/Nm³ 不可比**：均缺 HHV/LHV 基准与系统边界声明。

## 目录

- `tools/electrolyzer_lcoh.py` — LCOH 模型 + 交叉点扫描 + 反解敏感性
- `tools/claims_audit.py` — 主张台账审计（HHV/LHV 边界、E0 排除）
- `ledger/claims.csv` — 11 条公开主张（含负对照 H2-11）
- `docs/审计方法.md` / `docs/RESULTS.md` — 方法与结论
- `external/` — C-HY2 外协五件套（实测能耗曲线审计，EXTERNAL_NOT_RUN）
- `tests/` — 10 项 unittest

所有【假设】标注在代码注释中，均可被 CLI 覆盖。
