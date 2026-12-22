#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_hydrogen.py — 外协实测数据一键分析（E-J1/E-J2/E-J3）。

用法：python analyze_hydrogen.py external/data.csv
数据格式见 external/data_template.csv。零第三方依赖。
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import electrolyzer_lcoh as lcoh  # noqa: E402

CLAIMS = {"隆基氢能": 4.2, "隆基 ALK Hi1": 4.0}   # 主张值 kWh/Nm3（ledger H2-01/02）


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print("用法: python analyze_hydrogen.py <data.csv>")
        print("（EXTERNAL_NOT_RUN：数据未到）")
        return 2
    with open(argv[0], encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    ok = []
    for r in rows:
        if not r.get("basis_hhv_lhv") or not r.get("system_boundary"):
            print("拒收（缺边界）:", r.get("vendor"), r.get("date"))
            continue
        try:
            v = float(r["avg_kwh_per_nm3"])
        except (KeyError, ValueError):
            print("拒收（缺数值）:", r.get("vendor"))
            continue
        ok.append((r["vendor"], v, r.get("basis_hhv_lhv")))
    print("有效行: %d" % len(ok))
    for vendor, v, basis in ok:
        claim = CLAIMS.get(vendor)
        if claim:
            dev = (v - claim) / claim * 100
            verdict = "E2 复核通过" if abs(dev) <= 5 else "偏差>5% -> 跨口径不可比"
            print("E-J1 %s: 实测 %.2f vs 主张 %.2f (%+.1f%%) -> %s [%s]"
                  % (vendor, v, claim, dev, verdict, basis))
    # E-J2：用实测均值替换基准电耗重算交叉点
    if ok:
        pem = dict(lcoh.BASE["pem"])
        alk = dict(lcoh.BASE["alk"])
        vals = [v for _, v, _ in ok]
        alk["kwh_per_nm3"] = sum(vals) / len(vals)
        cross = lcoh.find_crossover(4000, alk=alk, pem=pem)
        print("E-J2 重算交叉点: %s USD/kWh（窗口 [0.06, 0.08]）" % cross["price"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
