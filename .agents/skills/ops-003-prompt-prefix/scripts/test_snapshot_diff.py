"""snapshot_diff.diff 的測試（只用標準庫）：python skills/ops-003-prompt-prefix/scripts/test_snapshot_diff.py"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snapshot_diff as sd  # noqa: E402


def obj(**kw):
    o = {"type": "Brep", "layer": "A::wall", "name": "W1", "hidden": False, "locked": False, "crc": 1,
         "bb": [0, 0, 0, 1000, 120, 3000], "vol": 3.6e8, "faces": 6, "ut": 0}
    o.update(kw)
    return o


BASE = {"objects": {"a": obj(), "b": obj(name="W2", crc=2), "c": obj(name="W3", crc=3)}, "layers": ["A", "A::wall"]}


class T(unittest.TestCase):
    def test_same(self):
        r = sd.diff(BASE, copy.deepcopy(BASE))
        self.assertFalse(r["model_changed"])
        self.assertEqual(sum(r["summary"].values()), 0)

    def test_added_deleted(self):
        after = copy.deepcopy(BASE)
        del after["objects"]["c"]
        after["objects"]["d"] = obj(name="W4", crc=4)
        r = sd.diff(BASE, after)
        self.assertEqual([x["id"] for x in r["added"]], ["d"])
        self.assertEqual([x["id"] for x in r["deleted"]], ["c"])
        self.assertEqual((r["count_before"], r["count_after"]), (3, 3))
        self.assertTrue(r["model_changed"])

    def test_move(self):
        after = copy.deepcopy(BASE)
        after["objects"]["a"].update(crc=9, bb=[50, 0, 0, 1050, 120, 3000])
        g = sd.diff(BASE, after)["geometry"]
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["kind"], "移動")
        self.assertEqual(g[0]["move"], [50, 0, 0])

    def test_reshape(self):
        after = copy.deepcopy(BASE)
        after["objects"]["a"].update(crc=9, vol=3.0e8, faces=10)
        g = sd.diff(BASE, after)["geometry"][0]
        self.assertEqual(g["kind"], "改形狀")
        self.assertEqual(g["vol_diff_m3"], -0.06)
        self.assertEqual(g["faces"], [6, 10])

    def test_attributes(self):
        after = copy.deepcopy(BASE)
        after["objects"]["a"].update(layer="A::floor", name="F1", ut=5, hidden=True)
        after["layers"].append("A::floor")
        r = sd.diff(BASE, after)
        self.assertEqual(r["layer"][0]["after"], "A::floor")
        self.assertEqual(r["name"][0]["after"], "F1")
        self.assertEqual(len(r["usertext"]), 1)
        self.assertEqual(r["hidden"], ["a"])
        self.assertEqual(r["layers_added"], ["A::floor"])
        self.assertEqual(r["geometry"], [])

    def test_display_only_is_not_model_change(self):
        after = copy.deepcopy(BASE)
        after["objects"]["a"]["hidden"] = True
        after["objects"]["b"]["locked"] = True
        r = sd.diff(BASE, after)
        self.assertFalse(r["model_changed"])
        self.assertEqual((r["hidden"], r["locked"]), (["a"], ["b"]))

    def test_solid_lost(self):
        after = copy.deepcopy(BASE)
        after["objects"]["a"].update(crc=9, vol=None, faces=5)
        g = sd.diff(BASE, after)["geometry"][0]
        self.assertEqual((g["solid_before"], g["solid_after"]), (True, False))


if __name__ == "__main__":
    unittest.main()
