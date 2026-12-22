#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""electrolyzer_lcoh.py — 绿氢电解槽 LCOH 统一测算器（开源可改假设）。

来源立项：garden-feasibility portfolio 11（绿氢电解槽）。
================================================================
目标：用同一套公开参数模型，对 ALK（碱式）/ PEM 两种路线做全生命周期
制氢成本（LCOH, $/kg-H2）测算，并定位「碱式/PEM 交叉点」——
即电价高到什么程度后高 CAPEX 的 PEM 反而更划算。

【假设】（教科书级，均可在 CLI 改写）：
  A1  LCOH = 年化 CAPEX 分摊 + 电费 + 固定运维，除以年产氢量。
  A2  年产氢量 = 年运行小时 × (额定功率 × 负荷率) / 单位电耗(kWh/Nm3) × 0.0899 kg/Nm3。
      0.0899 kg/Nm3 为 H2 标准状态密度（教科书常数）。
  A3  电价与利用小时外生给定（场景扫描维度）。
  A4  CAPEX 年化用直线折旧 + 加权资金成本（WACC 作简化资本回收因子）。
  A5  PEM 相对碱式的优势只通过「单位电耗 + 负荷率 + CAPEX + 寿命」四参数体现，
      不引入未公开的隐性收益。

预注册判据（写死在 main，不允许事后挪动）：
  J1  在基准参数下，存在电价交叉点 P* ∈ [$0.06, $0.08]/kWh，
      使得 PEM 的 LCOH 从高于碱式翻转为低于碱式（立项书判据）。
  J2  负对照：把 PEM 的四个参数强制设为与碱式完全相同时，
      交叉点必须不存在（两条 LCOH 曲线全程重合，差值恒 0）。
  J3  单调性：LCOH 对电价单调不减、对年利用小时单调不增（结构性质）。
"""

import argparse
import csv
import json
import os
import sys

H2_KG_PER_NM3 = 0.0899  # 标准状态下氢气密度 kg/Nm3（教科书常数）

# ---- 基准参数（来源：立项书 + 厂商公开规格；每个字段都可被 CLI 覆盖）----
BASE = {
    "alk": {
        "name": "碱式 ALK",
        "capex_cny_per_kw": 4000.0,     # 【假设】国产大型 ALK 系统 CAPEX 量级
        "kwh_per_nm3": 4.3,             # 隆基 ALK G 公开 4.2、Hi1 公开 4.0；取 4.3 中位
        "load_factor": 0.85,            # 碱式负荷调节范围较窄【假设】
        "lifetime_y": 20,               # 教科书折旧年限
        "opex_pct": 0.03,               # 年固定运维占 CAPEX 比【假设】
    },
    "pem": {
        "name": "PEM",
        "capex_cny_per_kw": 12000.0,    # 【假设】行业测算「PEM 成本为碱式 3-4 倍」取 3 倍
        "kwh_per_nm3": 4.0,             # PEM 先进系统公开下沿（含加压交付省压缩机）【假设】
        "load_factor": 0.95,            # PEM 动态响应好、负荷率高【假设】
        "lifetime_y": 15,
        "opex_pct": 0.04,
    },
}

WACC = 0.08          # 加权资金成本【假设】
CNY_TO_USD = 7.2     # 汇率【假设】


def lcoh_cny_per_kg(tech, price_usd_per_kwh, hours, wacc=WACC):
    """年化全生命周期制氢成本，单位：元/kg-H2。电价入参为 USD/kWh（立项书口径）。"""
    capex = tech["capex_cny_per_kw"]
    annual_capex = capex / tech["lifetime_y"] + capex * wacc
    annual_opex = capex * tech["opex_pct"]
    # 年产氢量 kg = hours * load * (1/kwh_per_nm3) * kg_per_nm3
    annual_kg = hours * tech["load_factor"] / tech["kwh_per_nm3"] * H2_KG_PER_NM3
    if annual_kg <= 0:
        raise ValueError("年产氢量必须为正")
    price_cny = price_usd_per_kwh * CNY_TO_USD
    elec_cny_per_kg = price_cny * (tech["kwh_per_nm3"] / H2_KG_PER_NM3)
    return (annual_capex + annual_opex) / annual_kg + elec_cny_per_kg


def lcoh_usd_per_kg(tech, price_usd_per_kwh, hours, wacc=WACC):
    return lcoh_cny_per_kg(tech, price_usd_per_kwh, hours, wacc) / CNY_TO_USD


def find_crossover(hours, price_lo=0.01, price_hi=1.00, step=0.0005,
                   alk=None, pem=None, wacc=WACC):
    """扫描电价（USD/kWh），找 PEM LCOH 从高于碱式变为低于碱式的翻转点。

    返回 dict(price=首个满足条件的电价 USD/kWh, found=bool, diff=...)。
    负对照（两技术同参数）下应当 found=False。
    """
    alk = alk or BASE["alk"]
    pem = pem or BASE["pem"]
    n = int(round((price_hi - price_lo) / step))
    prev_diff = None
    for i in range(n + 1):
        p = price_lo + i * step
        d = lcoh_cny_per_kg(pem, p, hours, wacc) - lcoh_cny_per_kg(alk, p, hours, wacc)
        if prev_diff is not None and prev_diff > 0 and d <= 0:
            return {"found": True, "price": round(p, 4), "diff": d}
        prev_diff = d
    return {"found": False, "price": None, "diff": prev_diff}


def monotonicity_check(tech, hours=4000, wacc=WACC):
    """J3：LCOH 对电价单调不减、对小时单调不增。返回 violations 列表。"""
    bad = []
    prices = [0.03, 0.06, 0.10, 0.20, 0.40]
    vals = [lcoh_cny_per_kg(tech, p, hours, wacc) for p in prices]
    for i in range(1, len(vals)):
        if vals[i] < vals[i - 1] - 1e-9:
            bad.append("电价单调性破坏 @%.2f" % prices[i])
    hourss = [1000, 2000, 4000, 6000, 8000]
    vals2 = [lcoh_cny_per_kg(tech, 0.10, h, wacc) for h in hourss]
    for i in range(1, len(vals2)):
        if vals2[i] > vals2[i - 1] + 1e-9:
            bad.append("小时单调性破坏 @%d" % hourss[i])
    return bad


def find_capex_ratio_for_window(hours, lo=0.06, hi=0.08, wacc=WACC,
                                ratios=None):
    """敏感性：求使交叉点落进 [lo, hi] USD/kWh 窗口的 PEM/ALK CAPEX 倍数区间。

    这是「反解」——若基准 3 倍不成立，量化成立需要几倍。
    """
    if ratios is None:
        ratios = [1.0 + 0.05 * i for i in range(0, 61)]  # 1.00 .. 4.00
    hits = []
    for r in ratios:
        pem = dict(BASE["pem"])
        pem["capex_cny_per_kw"] = BASE["alk"]["capex_cny_per_kw"] * r
        cross = find_crossover(hours, alk=BASE["alk"], pem=pem, wacc=wacc)
        if cross["found"] and lo <= cross["price"] <= hi:
            hits.append({"capex_ratio": round(r, 2), "crossover_usd_per_kwh": cross["price"]})
    return hits


def run_scene(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    report = {"preregistered": {"J1_window_usd_per_kwh": [0.06, 0.08]},
              "scenes": []}

    # J1 基准场景：年利用小时 4000（风光耦合折中）
    hours = 4000
    cross = find_crossover(hours)
    j1_pass = bool(cross["found"] and 0.06 <= (cross["price"] or 0) <= 0.08)
    scene1 = {
        "name": "J1 基准（hours=4000, PEM CAPEX=3x）", "hours": hours,
        "crossover_usd_per_kwh": cross["price"], "found": cross["found"],
        "j1_pass": j1_pass,
    }
    # 反解：交叉点要落进窗口，CAPEX 需要几倍
    hits = find_capex_ratio_for_window(hours)
    scene1["capex_ratio_window_hits"] = hits
    if not j1_pass and hits:
        scene1["note"] = ("基准 3 倍 CAPEX 下交叉点不在窗口；"
                          "交叉点落进 $0.06-0.08 需 CAPEX 倍数 %s" %
                          [h["capex_ratio"] for h in hits])
    report["scenes"].append(scene1)

    # J2 负对照：PEM 强制与碱式同参数
    same = dict(BASE["alk"])
    same["name"] = "PEM(负对照=碱式参数)"
    cross_neg = find_crossover(hours, alk=BASE["alk"], pem=same)
    j2_pass = (not cross_neg["found"]) and abs(
        lcoh_cny_per_kg(same, 0.10, hours) - lcoh_cny_per_kg(BASE["alk"], 0.10, hours)) < 1e-9
    report["scenes"].append({
        "name": "J2 负对照（同参数）", "hours": hours,
        "crossover_found": cross_neg["found"], "j2_pass": j2_pass,
    })

    # J3 单调性
    viol = monotonicity_check(BASE["alk"]) + monotonicity_check(BASE["pem"])
    j3_pass = not viol
    report["scenes"].append({"name": "J3 单调性", "violations": viol, "j3_pass": j3_pass})

    # 场景矩阵（电价 x 小时）导出 CSV
    path = os.path.join(out_dir, "lcoh_matrix.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hours", "price_usd_per_kwh", "alk_cny_per_kg", "pem_cny_per_kg",
                    "alk_usd_per_kg", "pem_usd_per_kg", "pem_minus_alk"])
        for h in (2000, 3000, 4000, 5000, 6000):
            for p in (0.03, 0.05, 0.07, 0.10, 0.12, 0.20):
                a = lcoh_cny_per_kg(BASE["alk"], p, h)
                b = lcoh_cny_per_kg(BASE["pem"], p, h)
                w.writerow([h, p, round(a, 3), round(b, 3),
                            round(a / CNY_TO_USD, 3), round(b / CNY_TO_USD, 3),
                            round(b - a, 3)])
    report["matrix_csv"] = path

    report["verdict"] = {"J1": "PASS" if j1_pass else "FAIL",
                         "J2": "PASS" if j2_pass else "FAIL",
                         "J3": "PASS" if j3_pass else "FAIL"}
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="绿氢电解槽 LCOH 统一测算器")
    ap.add_argument("--scene", default="all", help="all 或场景名")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "out"))
    ap.add_argument("--hours", type=int, default=4000)
    ap.add_argument("--price", type=float, default=0.10, help="元/kWh")
    args = ap.parse_args(argv)

    if args.scene == "all":
        rep = run_scene(args.out)
        print(json.dumps(rep["verdict"], ensure_ascii=False))
        for s in rep["scenes"]:
            keys = {k: v for k, v in s.items()
                    if k.endswith("pass") or k in ("crossover_usd_per_kwh", "note")}
            print(" -", s["name"], "->", keys)
        print("matrix:", rep["matrix_csv"])
        return 0 if all(v == "PASS" for v in rep["verdict"].values()) else 1
    a = lcoh_cny_per_kg(BASE["alk"], args.price, args.hours)
    b = lcoh_cny_per_kg(BASE["pem"], args.price, args.hours)
    print("ALK LCOH: %.2f 元/kg (%.2f USD/kg)" % (a, a / CNY_TO_USD))
    print("PEM LCOH: %.2f 元/kg (%.2f USD/kg)" % (b, b / CNY_TO_USD))
    return 0


if __name__ == "__main__":
    sys.exit(main())
