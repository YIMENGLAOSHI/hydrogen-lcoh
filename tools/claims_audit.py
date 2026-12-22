#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""claims_audit.py — 绿氢电解槽公开主张台账审计器。

方法学（与 garden-feasibility 数据纪律一致）：
  1. 每条主张必须登记 value / unit / scope_declared / evidence 级。
  2. 电耗类主张（kWh/Nm3）必须声明测量边界：HHV 或 LHV 基准、
     系统边界（槽体 or 整流+辅机）。缺边界 -> 跨口径不可比（违规）。
  3. 证据分级 E2(已投运/已发表) > E1(厂商公开) > E0(未找到)。
  4. E0 主张不得进入任何排行/结论。

预注册判据：
  J4  负对照：一条完整声明边界+来源的电耗主张必须判 PASS。
  J5  任何缺 HHV/LHV 基准的 kWh/Nm3 主张必须被判违规（不可比）。
  J6  E0 主张在输出中必须被显式标记 excluded=True。
"""

import argparse
import csv
import os
import sys

REQUIRED = ["id", "vendor", "claim", "value", "unit", "scope_declared",
            "evidence", "source", "date"]


def audit_row(row):
    violations, notes = [], []
    row = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
    unit = row.get("unit", "")
    scope = row.get("scope_declared", "")
    evidence = row.get("evidence", "E0")
    value = row.get("value", "")

    excluded = evidence == "E0"

    # 电耗类：必须声明 HHV/LHV + 系统边界
    if unit == "kWh/Nm3":
        if not value:
            violations.append("电耗主张缺 value -> E0 降级")
            excluded = True
        if "HHV" not in scope and "LHV" not in scope:
            violations.append("电耗缺 HHV/LHV 基准 -> 跨口径不可比")
        if "槽体" not in scope and "系统" not in scope:
            violations.append("电耗缺系统边界（槽体/系统）-> 跨口径不可比")

    # 成本/面积类：必须声明对比基线
    if unit in ("CAPEX_pct", "area_pct") and "vs" not in scope:
        violations.append("降幅类主张缺对比基线（scope 需含 vs ...）-> 不可比")

    # 数量类：必须声明统计口径时点
    if unit in ("Nm3/h", "unit_count") and not scope:
        violations.append("产能/装机量缺口径声明（时点/范围）")

    if excluded:
        notes.append("E0：未找到独立验证，排除出任何排行/结论")
    return {"id": row.get("id", "?"), "vendor": row.get("vendor", "?"),
            "value": value, "unit": unit,
            "scope": scope or "未声明", "evidence": evidence,
            "excluded": excluded, "violations": violations, "notes": notes}


def audit_file(path):
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    missing = [c for c in REQUIRED if c not in (rows[0].keys() if rows else [])]
    if missing:
        raise ValueError("台账缺列: %s" % missing)
    return [audit_row(r) for r in rows]


def main(argv=None):
    ap = argparse.ArgumentParser(description="绿氢电解槽主张台账审计")
    ap.add_argument("--ledger",
                    default=os.path.join(os.path.dirname(__file__), "..", "ledger", "claims.csv"))
    args = ap.parse_args(argv)
    results = audit_file(args.ledger)
    n_viol = 0
    for r in results:
        flag = "EXCLUDED" if r["excluded"] else ("VIOLATION" if r["violations"] else "OK")
        if r["violations"]:
            n_viol += 1
        print("%-5s %-10s %-8s %s" % (r["id"], r["vendor"], flag, r["value"]))
        for v in r["violations"]:
            print("      !", v)
    print("---")
    print("rows=%d violations=%d excluded(E0)=%d" % (
        len(results), n_viol, sum(1 for r in results if r["excluded"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
