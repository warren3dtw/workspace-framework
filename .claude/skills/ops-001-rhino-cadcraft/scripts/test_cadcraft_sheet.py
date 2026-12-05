"""cadcraft_sheet 的測試：只測產生指令和幾何判斷的部分，不需要 cadcraft-cli。"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadcraft_sheet as cs  # noqa: E402


def params(command):
    return json.loads(command.split(" ", 1)[1])


class Geometry(unittest.TestCase):
    def test_crosses(self):
        self.assertTrue(cs.crosses((0, 0), (10, 10), (0, 10), (10, 0)))
        self.assertFalse(cs.crosses((0, 0), (10, 0), (0, 5), (10, 5)))
        self.assertFalse(cs.crosses((0, 0), (10, 10), (10, 10), (20, 0)))      # 端點相接不算

    def test_text_width_estimate_grows_with_text(self):
        self.assertGreater(cs.text_width("木枕梁 140×140", 10), cs.text_width("木枕梁", 10))
        self.assertAlmostEqual(cs.text_width("AB", 10), 16.0)                  # 沒給字型：估計值

    def test_text_width_with_missing_font_falls_back(self):
        self.assertAlmostEqual(cs.text_width("AB", 10, "no-such-font.ttf"), 16.0)


class Labels(unittest.TestCase):
    ITEMS = [("甲", [100, 0]), ("乙", [100, 100]), ("丙", [100, 50])]

    def _segments(self, placed):
        return [(cs.leader_start(t, at, 5), tgt) for t, at, tgt in placed]

    def test_column_has_no_crossing(self):
        placed = cs.order_column(self.ITEMS, 0, 100, 20, 5)
        segs = self._segments(placed)
        for i in range(len(segs)):
            for j in range(i + 1, len(segs)):
                self.assertFalse(cs.crosses(segs[i][0], segs[i][1], segs[j][0], segs[j][1]))
        self.assertEqual([t for t, _, _ in placed], ["乙", "丙", "甲"])

    def test_near_target_below_far_targets(self):
        # 近的目標如果排在中間，會被往更下面去的引線穿過；要排到最下面
        items = [("遠上", [300, 90]), ("近", [60, 40]), ("遠下", [300, 10])]
        segs = self._segments(cs.order_column(items, 0, 100, 20, 5))
        self.assertFalse(any(cs.crosses(segs[i][0], segs[i][1], segs[j][0], segs[j][1])
                             for i in range(3) for j in range(i + 1, 3)))

    def test_label_text_always_has_height(self):
        cmds = cs.label("屋面板", [0, 0], [50, 50], 12.5, layer="S-ANNO-NOTE")
        text = next(c for c in cmds if c.startswith("--cmd=text "))
        self.assertEqual(params(text)["height"], 12.5)

    def test_right_side_leader_starts_left_of_text(self):
        self.assertLess(cs.leader_start("abc", [100, 0], 5, side="right")[0], 100)
        self.assertGreater(cs.leader_start("abc", [100, 0], 5, side="left")[0], 100)


class Dimensions(unittest.TestCase):
    def test_chain(self):
        cmds = cs.dim_chain([[0, 0], [100, 0], [250, 0]], at_y=-50)
        self.assertEqual(len(cmds), 2)
        self.assertEqual(params(cmds[1])["at"], [175.0, -50])

    def test_vertical_at_on_the_points_is_rejected(self):
        with self.assertRaises(ValueError):
            cs.dim_chain([[10, 0], [10, 100]], at_x=10)

    def test_zero_length_is_rejected(self):
        with self.assertRaises(ValueError):
            cs.dim_chain([[0, 0], [0, 100]], at_y=-50)

    def test_needs_exactly_one_side(self):
        with self.assertRaises(ValueError):
            cs.dim_chain([[0, 0], [1, 0]])


class Sheets(unittest.TestCase):
    def test_viewport_center_is_content_center(self):
        vp = cs.viewport_for([0, 0, 2000, 1000], 20, [20, 40, 400, 280])
        self.assertEqual(vp["center"], [1000.0, 500.0])

    def test_content_too_big_is_rejected(self):
        with self.assertRaises(ValueError):
            cs.viewport_for([0, 0, 2000, 1000], 2, [20, 40, 400, 280])

    def test_sheet_texts_have_height_and_viewport_follows_mview(self):
        cmds = cs.sheet("A-101", "平面圖", "案名", "附註",
                        [{"rect": [20, 40, 400, 280], "scale": 20, "content": [0, 0, 2000, 1000], "caption": "平面"}])
        texts = [params(c) for c in cmds if c.startswith("--cmd=text ")]
        self.assertTrue(texts and all(t.get("height") for t in texts))
        i = next(i for i, c in enumerate(cmds) if c.startswith("--cmd=mview "))
        self.assertTrue(cmds[i + 1].startswith("--cmd=viewport.set "))
        self.assertEqual(params(cmds[i + 1])["handle"], "{last}")


if __name__ == "__main__":
    unittest.main()
