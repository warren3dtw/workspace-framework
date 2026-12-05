"""新建專案腳本的單元測試：代號和模式的檢查、同名資料夾、.gitignore 的段落。不會建立任何專案。"""
import unittest

import new_project as np

CFG = {"modes": {"general": {}, "drawing": {}, "animation": {}}, "projects": [{"id": "city-library"}]}


class NewProjectTest(unittest.TestCase):
    def test_good_input_has_no_problems(self):
        self.assertEqual(np.problems("riverside-park", ["drawing", "animation"], CFG, ["city-library"]), [])

    def test_all_modes_skips_general(self):
        self.assertEqual(np.all_modes(CFG), ["drawing", "animation"])
        self.assertEqual(np.all_modes({"modes": {"general": {}}}), ["general"])

    def test_bad_ids(self):
        for pid in ("河濱公園", "Riverside-Park", "riverside park", "riverside_park", "-x", ""):
            self.assertTrue(np.problems(pid, ["general"], CFG, []), pid)

    def test_registered_and_unknown_mode(self):
        self.assertEqual(len(np.problems("city-library", ["general"], CFG, ["city-library"])), 1)
        self.assertTrue(np.problems("abc", ["cad"], CFG, []))
        self.assertTrue(np.problems("abc", [], CFG, []))

    def test_same_name_folder_ignoring_case(self):
        out = np.problems("hillside-house", ["general"], CFG, ["Hillside-House"])
        self.assertEqual(len(out), 1)
        self.assertIn("Hillside-House", out[0])

    def test_missing_file(self):
        self.assertTrue(np.problems("abc", ["general"], CFG, [], ["no/such/file.pdf"]))

    def test_gitignore_block_goes_under_the_section(self):
        text = "a\n# ===== 案件資料只進一部分 =====\n# 新專案照下面這一段複製、換掉專案名稱\n# old\nwork/old/**\n"
        new, changed = np.add_gitignore(text, "abc", "標題")
        self.assertTrue(changed)
        lines = new.splitlines()
        i = lines.index("# abc（標題）")
        self.assertEqual(i, 3)
        self.assertEqual(lines[i + 1:i + 7], ["work/abc/**", "!work/abc/**/", "!work/abc/**/*.py",
                                              "!work/abc/**/*.json", "!work/abc/**/*.csv", "!work/abc/**/.gitkeep"])
        self.assertEqual(lines[i + 7:], ["# old", "work/old/**"])
        self.assertEqual(np.add_gitignore(new, "abc"), (new, False))

    def test_gitignore_without_section_appends(self):
        new, changed = np.add_gitignore("x\n", "abc")
        self.assertTrue(changed)
        self.assertTrue(new.startswith("x\n# abc\nwork/abc/**\n"))


if __name__ == "__main__":
    unittest.main()
