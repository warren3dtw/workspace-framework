"""看板腳本的單元測試：讀寫格式、加卡片、換欄、改字、刪除、找不到卡片時不寫檔。"""
import importlib
import os
import tempfile
import unittest
from pathlib import Path


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "BOARD.md"
        os.environ["WS_BOARD"] = str(self.path)
        import board
        self.board = importlib.reload(board)

    def tearDown(self):
        os.environ.pop("WS_BOARD", None)
        self.tmp.cleanup()

    def cards(self, lane):
        return {l["name"]: l["cards"] for l in self.board.as_json()["lanes"]}[lane]

    def test_empty_board_has_five_lanes(self):
        self.assertEqual([l["name"] for l in self.board.as_json()["lanes"]], ["可能新增", "待辦", "進行中", "待審查", "完成"])

    def test_add_order_and_top(self):
        self.board.apply({"op": "add", "text": "[p] 甲"})
        self.board.apply({"op": "add", "text": "乙"})
        self.board.apply({"op": "add", "text": "丙", "top": True})
        self.assertEqual(self.cards("待辦"), ["丙", "[p] 甲", "乙"])
        self.assertIn("\n## 待辦\n\n- 丙\n- [p] 甲\n- 乙\n", self.path.read_text(encoding="utf-8"))

    def test_move_edit_rm(self):
        for t in ("甲", "乙", "丙"):
            self.board.apply({"op": "add", "text": t})
        self.board.apply({"op": "move", "lane": "待辦", "text": "丙", "to": "進行中"})
        self.board.apply({"op": "move", "lane": "待辦", "text": "乙", "to": "待辦", "before": "甲"})
        self.assertEqual(self.cards("待辦"), ["乙", "甲"])
        self.assertEqual(self.cards("進行中"), ["丙"])
        self.board.apply({"op": "edit", "lane": "進行中", "text": "丙", "new": "丙  改過"})
        self.assertEqual(self.cards("進行中"), ["丙 改過"])
        self.board.apply({"op": "rm", "lane": "待辦", "text": "甲"})
        self.assertEqual(self.cards("待辦"), ["乙"])

    def test_missing_card_or_lane_changes_nothing(self):
        self.board.apply({"op": "add", "text": "甲"})
        before = self.path.read_text(encoding="utf-8")
        for op in ({"op": "rm", "lane": "待辦", "text": "沒有"},
                   {"op": "move", "lane": "待辦", "text": "甲", "to": "沒有這欄"},
                   {"op": "add", "text": "   "}):
            with self.assertRaises(ValueError):
                self.board.apply(op)
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_hand_edited_file_is_kept(self):
        self.path.write_text("# 看板\n\n說明\n\n## 待辦\n- 甲\n備註行\n\n## 自訂欄\n- 乙\n\n## 完成\n", encoding="utf-8")
        self.board.apply({"op": "add", "text": "丙"})
        text = self.path.read_text(encoding="utf-8")
        for part in ("說明", "備註行", "## 自訂欄", "- 乙", "## 進行中", "- 丙"):
            self.assertIn(part, text)
        self.assertEqual([n for n, _, _ in self.board.numbered(self.board.load()[1])], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
