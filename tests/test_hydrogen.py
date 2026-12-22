#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hydrogen-lcoh 测试（Python 3.8+ unittest，零第三方依赖）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import claims_audit
import electrolyzer_lcoh as lcoh


class TestLcohModel(unittest.TestCase):
    def test_h2_density_constant(self):
        """教科书常数：标况 H2 密度 0.0899 kg/Nm3。"""
        self.assertAlmostEqual(lcoh.H2_KG_PER_NM3, 0.0899, places=4)

    def test_lcoh_positive_and_elec_dominant_at_high_price(self):
        """结构性质：高电价下电费占主导（LCOH 随电价近线性增长）。"""
        lo = lcoh.lcoh_cny_per_kg(lcoh.BASE["alk"], 0.03, 4000)
        hi = lcoh.lcoh_cny_per_kg(lcoh.BASE["alk"], 0.30, 4000)
        self.assertGreater(lo, 0)
        self.assertGreater(hi, lo * 3)

    def test_monotonicity_j3(self):
        """J3：电价单调不减、小时单调不增。"""
        for key in ("alk", "pem"):
            self.assertEqual(lcoh.monotonicity_check(lcoh.BASE[key]), [])

    def test_negative_control_j2(self):
        """J2 负对照：同参数 -> 曲线恒等、无交叉点。"""
        same = dict(lcoh.BASE["alk"])
        cross = lcoh.find_crossover(4000, alk=lcoh.BASE["alk"], pem=same)
        self.assertFalse(cross["found"])
        a = lcoh.lcoh_cny_per_kg(lcoh.BASE["alk"], 0.10, 4000)
        b = lcoh.lcoh_cny_per_kg(same, 0.10, 4000)
        self.assertAlmostEqual(a, b, places=9)

    def test_crossover_moves_with_capex(self):
        """结构性质：PEM CAPEX 越接近碱式，交叉点电价越低（可落在窗口内）。"""
        out = lcoh.find_capex_ratio_for_window(4000)
        self.assertTrue(out, "1.0-4.0 倍扫描中应存在落进 $0.06-0.08 窗口的倍数")
        for h in out:
            self.assertGreaterEqual(h["capex_ratio"], 1.0)
            self.assertLessEqual(h["capex_ratio"], 4.0)

    def test_crossover_price_decreasing_in_ratio(self):
        """结构性质：CAPEX 倍数越大，交叉点电价越高（或不存在）。"""
        prev = None
        for r in (1.1, 1.2, 1.3, 1.5):
            pem = dict(lcoh.BASE["pem"])
            pem["capex_cny_per_kw"] = lcoh.BASE["alk"]["capex_cny_per_kw"] * r
            cross = lcoh.find_crossover(4000, alk=lcoh.BASE["alk"], pem=pem)
            self.assertTrue(cross["found"], "ratio %.1f 应有交叉点" % r)
            if prev is not None:
                self.assertGreater(cross["price"], prev)
            prev = cross["price"]


class TestClaimsAudit(unittest.TestCase):
    ROWS = [
        {"id": "X-1", "vendor": "V", "claim": "c", "value": "4.5", "unit": "kWh/Nm3",
         "scope_declared": "HHV 基准；系统边界=槽体+整流", "evidence": "E2",
         "source": "s", "date": "2026-01-01"},
        {"id": "X-2", "vendor": "V", "claim": "c", "value": "4.2", "unit": "kWh/Nm3",
         "scope_declared": "", "evidence": "E1",
         "source": "s", "date": "2026-01-01"},
        {"id": "X-3", "vendor": "V", "claim": "c", "value": "5000", "unit": "Nm3/h",
         "scope_declared": "", "evidence": "E0", "source": "", "date": ""},
    ]

    def test_negative_control_j4(self):
        """J4 负对照：边界+来源齐备的电耗主张判 PASS。"""
        r = claims_audit.audit_row(self.ROWS[0])
        self.assertEqual(r["violations"], [])
        self.assertFalse(r["excluded"])

    def test_missing_basis_violation_j5(self):
        """J5：缺 HHV/LHV 基准的电耗主张必须判违规。"""
        r = claims_audit.audit_row(self.ROWS[1])
        self.assertTrue(any("HHV/LHV" in v for v in r["violations"]))

    def test_e0_excluded_j6(self):
        """J6：E0 主张必须 excluded=True。"""
        r = claims_audit.audit_row(self.ROWS[2])
        self.assertTrue(r["excluded"])

    def test_ledger_file(self):
        """台账文件整体可审计，负对照行 H2-11 无违规。"""
        path = os.path.join(HERE, "..", "ledger", "claims.csv")
        results = claims_audit.audit_file(path)
        self.assertGreaterEqual(len(results), 11)
        neg = [r for r in results if r["id"] == "H2-11"]
        self.assertEqual(neg[0]["violations"], [])


if __name__ == "__main__":
    unittest.main()
