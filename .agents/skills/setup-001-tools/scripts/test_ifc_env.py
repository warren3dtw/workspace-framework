"""ifc_env.py 的判斷邏輯（不需要 IfcOpenShell 或 Rhino）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ifc_env as E  # noqa: E402
import unittest


def ok(names):
    return {n: {"ok": n in names} for n in E.ITEMS}


class T(unittest.TestCase):
    def test_vtuple(self):
        assert E.vtuple("0.9.0.post1") == (0, 9, 0)
        assert E.vtuple("8.37.26307.15001") == (8, 37, 26307)
        assert E.vtuple("2.5") == (2, 5, 0)


    def test_compare(self):
        assert E.compare("0.9.0.post1", "0.9.0.post1") == "same"
        assert E.compare("0.8.4", "0.9.0") == "older"
        assert E.compare("0.10.0", "0.9.0") == "newer"
        assert E.compare("", "0.9.0") == "unknown"


    def test_decide_all_present(self):
        code, req, opt = E.decide(ok(E.ITEMS), "export")
        assert code == 0 and req == [] and opt == []


    def test_export_without_numpy_continues(self):
        code, req, opt = E.decide(ok({"python", "ifcopenshell", "rhino"}), "export")
        assert code == 0 and "numpy" in opt and req == []


    def test_import_needs_numpy(self):
        code, req, _ = E.decide(ok({"python", "ifcopenshell", "rhino"}), "import")
        assert code == 2 and req == ["numpy"]


    def test_missing_ifcopenshell_goes_install(self):
        code, req, _ = E.decide(ok({"python", "numpy", "rhino"}), "all")
        assert code == 2 and "ifcopenshell" in req


    def test_plugin_is_info_only(self):
        code, req, opt = E.decide(ok({"python", "ifcopenshell", "numpy", "openpyxl", "rhino"}), "all")
        assert code == 0 and "rhino_ifc_plugin" not in req + opt


if __name__ == "__main__":
    unittest.main()
