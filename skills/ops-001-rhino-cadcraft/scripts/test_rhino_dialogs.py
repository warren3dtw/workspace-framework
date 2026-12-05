"""rhino_dialogs 的測試：比對邏輯在任何電腦都跑；Windows 上另外開一個真的訊息視窗，測偵測、白名單和關閉。"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rhino_dialogs as rd  # noqa: E402

RULES = [{"id": "va", "title": "VisualARQ", "text_contains": ["授權已過期"], "action": {"button": "取消"}}]


def win(title, texts, owner=1):
    return {"hwnd": 1, "pid": 1, "title": title, "texts": texts, "owner": owner}


class Matching(unittest.TestCase):
    def test_match(self):
        self.assertEqual(rd.match_rule(win("VisualARQ", ["您的VisualARQ授權已過期", "取消"]), RULES)["id"], "va")

    def test_title_must_be_exact(self):
        self.assertIsNone(rd.match_rule(win("VisualARQ 設定", ["授權已過期"]), RULES))

    def test_text_must_be_present(self):
        self.assertIsNone(rd.match_rule(win("VisualARQ", ["要儲存變更嗎？"]), RULES))

    def test_unreadable_window_is_not_matched(self):
        self.assertIsNone(rd.match_rule(win("VisualARQ", []), RULES))

    def test_save_prompt_is_not_matched(self):
        self.assertIsNone(rd.match_rule(win("Rhinoceros", ["是否儲存變更至 未命名？", "是", "否", "取消"]), RULES))

    def test_norm_strips_accelerator(self):
        self.assertEqual(rd.norm(" 取消(&C) "), "取消(C)")

    def test_main_window(self):
        self.assertTrue(rd.is_main({"title": "未命名 - Rhinoceros 8", "owner": 0}))
        self.assertFalse(rd.is_main({"title": "VisualARQ", "owner": 0}))


class Whitelist(unittest.TestCase):
    def _write(self, rules):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump({"rules": rules}, f, ensure_ascii=False)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_shipped_whitelist_loads(self):
        self.assertIsInstance(rd.load_whitelist(rd.DEFAULT_WHITELIST), list)   # 框架預設是空的

    def test_rule_without_text_is_rejected(self):
        with self.assertRaises(ValueError):
            rd.load_whitelist(self._write([{"id": "x", "title": "Rhino", "action": {"close": True}}]))

    def test_rule_without_action_is_rejected(self):
        with self.assertRaises(ValueError):
            rd.load_whitelist(self._write([{"id": "x", "title": "Rhino", "text_contains": ["a"], "action": {}}]))


class EscPlan(unittest.TestCase):
    MAIN = {"hwnd": 1, "pid": 10, "title": "Untitled - Rhino 8", "owner": 0, "kind": "main", "size": [800, 600]}
    DLG = {"hwnd": 2, "pid": 10, "title": "VisualARQ", "owner": 1, "kind": "dialog", "size": [300, 200]}
    OTHER = {"hwnd": 3, "pid": 20, "title": "Untitled - Rhino 8", "owner": 0, "kind": "main", "size": [800, 600]}

    def test_sends_to_main_of_that_pid_only(self):
        w, why = rd.esc_plan([self.MAIN, self.OTHER], 10)
        self.assertEqual(w["hwnd"], 1)
        self.assertIsNone(why)

    def test_refuses_when_dialog_open(self):
        w, why = rd.esc_plan([self.MAIN, self.DLG, self.OTHER], 10)
        self.assertIsNone(w)
        self.assertIn("對話框", why)

    def test_refuses_unknown_pid(self):
        w, why = rd.esc_plan([self.MAIN], 99)
        self.assertIsNone(w)


@unittest.skipUnless(os.name == "nt", "只在 Windows 測真的視窗")
class LiveDialog(unittest.TestCase):
    """用 PowerShell 開一個訊息視窗當成 Rhino 的對話框。畫面上會閃一下。"""
    TITLE = "rhino-dialogs-test"

    def _popup(self, text):
        ps = ("Add-Type -AssemblyName System.Windows.Forms; "
              f"[System.Windows.Forms.MessageBox]::Show('{text}', '{self.TITLE}', 'OKCancel') | Out-Null")
        p = subprocess.Popen(["powershell", "-NoProfile", "-Command", ps])
        self.addCleanup(lambda: (p.kill() if p.poll() is None else None, p.wait()))
        for _ in range(50):
            hit = [w for w in rd.list_windows("powershell.exe") if w["title"] == self.TITLE]
            if hit:
                return p, hit[0]
            time.sleep(0.2)
        self.fail("測試視窗沒有出現")

    def test_whitelisted_dialog_is_dismissed_by_button(self):
        p, w = self._popup("license expired 12345")
        w = rd.describe(w)
        self.assertIn("license expired 12345", "\n".join(w["texts"]))
        buttons = [b for b in w["buttons"] if b not in ("關閉", "Close")]
        self.assertEqual(len(buttons), 2, w["buttons"])
        rules = [{"id": "t", "title": self.TITLE, "text_contains": ["12345"], "action": {"button": buttons[1]}}]
        self.assertEqual(rd.handle(w, rules)["result"], "dismissed")
        p.wait(timeout=10)

    def test_whitelisted_dialog_is_dismissed_by_close(self):
        p, w = self._popup("license expired 12345")
        rules = [{"id": "t", "title": self.TITLE, "text_contains": ["12345"], "action": {"close": True}}]
        self.assertEqual(rd.handle(rd.describe(w), rules)["result"], "dismissed")
        p.wait(timeout=10)

    def test_other_dialog_is_left_alone(self):
        p, w = self._popup("save changes?")
        rules = [{"id": "t", "title": self.TITLE, "text_contains": ["12345"], "action": {"close": True}}]
        self.assertEqual(rd.handle(rd.describe(w), rules)["result"], "not_whitelisted")
        self.assertIsNone(p.poll(), "不在白名單的視窗不應該被關掉")


if __name__ == "__main__":
    unittest.main()
