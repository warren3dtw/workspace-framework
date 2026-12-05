"""setup_check.py 的邏輯測試（不需要 Rhino、CADCraft）。用法：py test_setup_check.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import setup_check as sc


def all_ok():
    return {name: {"ok": True} for name, *_ in sc.ITEMS}


class Decide(unittest.TestCase):
    def test_all_present(self):
        self.assertEqual(sc.decide(all_ok(), "all"), (0, [], []))

    def test_missing_required_base(self):
        r = all_ok(); r["rhino"] = {"ok": False}; r["claude_rhino_mcp"] = {"ok": False}
        code, req, opt = sc.decide(r, "base")
        self.assertEqual(code, 2)
        self.assertEqual(req, ["rhino", "claude_rhino_mcp"])
        self.assertEqual(opt, [])

    def test_optional_only_does_not_block(self):
        r = all_ok()
        for k in ("cadcraft_mcp", "knowledge", "codex_cli", "codex_rhino_mcp", "git_identity"):
            r[k] = {"ok": False}
        code, req, opt = sc.decide(r, "all")
        self.assertEqual(code, 0)
        self.assertEqual(req, [])
        self.assertEqual(len(opt), 5)

    def test_ifc_packages_only_count_when_needed(self):
        r = all_ok(); r["ifcopenshell"] = {"ok": False}; r["pymupdf"] = {"ok": False}
        self.assertEqual(sc.decide(r, "base")[0], 0)
        self.assertEqual(sc.decide(r, "drawing")[1], ["pymupdf"])
        self.assertEqual(sc.decide(r, "ifc")[1], ["ifcopenshell"])
        self.assertEqual(sc.decide(r, "all")[1], ["pymupdf", "ifcopenshell"])

    def test_missing_result_counts_as_missing(self):
        self.assertEqual(sc.decide({}, "base")[0], 2)


class Config(unittest.TestCase):
    def test_claude_mcp_scopes(self):
        cfg = {"mcpServers": {"rhino": {"command": "x"}},
               "projects": {"C:/a/b": {"mcpServers": {"cadcraft": {"command": "y"}}}}}
        self.assertEqual(sc.claude_mcp(cfg, "rhino", "C:/zzz")[0], "user")
        self.assertTrue(sc.claude_mcp(cfg, "cadcraft", "C:\\a\\b")[0].startswith("local"))
        self.assertEqual(sc.claude_mcp(cfg, "cadcraft", "C:/other"), (None, None))

    def test_every_item_has_fix(self):
        for name, needs, level, use, fix in sc.ITEMS:
            self.assertTrue(use and fix, name)
            self.assertIn(level, ("required", "optional"))


if __name__ == "__main__":
    unittest.main()
