"""cadcraft_tool 的測試：用假的 cadcraft-cli（一支 Python 腳本）驗證錯誤檢查、分批、寫入保護和指令目錄。"""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadcraft_tool as cc  # noqa: E402

FAKE = r'''
import json, sys, os
a = sys.argv[1:]
log = os.environ["FAKE_LOG"]
with open(log, "a", encoding="utf-8") as f:
    f.write(json.dumps(a, ensure_ascii=False) + "\n")
if a[0] == "--version":
    print("cadcraft-cli 9.9.9")
elif a[0] == "commands":
    print(json.dumps([{"id": "plot", "aliases": [], "label": "Plot", "params": "{path, layout}", "interactive": False},
                      {"id": "-xref", "aliases": [], "label": "Xref", "params": "{option}", "interactive": False},
                      {"id": "layout.set", "aliases": [], "label": "Set Layout", "params": "{name}", "interactive": False}]))
elif a[0] == "info":
    print(json.dumps({"version": "AC1027"}))
elif a[0] == "run":
    for c in a[2:]:
        if c.startswith("--cmd="):
            cid = c[6:].split(" ")[0]
            if cid == "boom":
                print(json.dumps({"command": cid, "error": "no such command"}))
            elif cid == "shapes":
                print(json.dumps({"shapes": [{"handle": "9", "area": 12.5, "perimeter": 15.0}], "asked": c[6:]}, ensure_ascii=False))
            elif cid == "entities":
                print(json.dumps({"entities": [{"handle": "1", "layer": "A", "type": "Line"},
                                               {"handle": "2", "layer": "A", "type": "Text"}]}))
            else:
                print(json.dumps({"command": cid, "ok": True}))
    if "--save" in a:
        open(a[a.index("--save") + 1], "wb").write(b"saved")
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "workspace.json").write_text("{}", encoding="utf-8")
        fake = self.root / "fake_cli.py"
        fake.write_text(FAKE, encoding="utf-8")
        if os.name == "nt":
            launcher = self.root / "cadcraft-cli.cmd"
            launcher.write_text('@"%s" "%s" %%*\n' % (sys.executable, fake), encoding="utf-8")
        else:
            launcher = self.root / "cadcraft-cli"
            launcher.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, fake), encoding="utf-8")
            launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
        self.log = self.root / "calls.jsonl"
        self.old = {k: os.environ.get(k) for k in ("CADCRAFT_CLI", "FAKE_LOG", "WS_ROOT")}
        os.environ.update(CADCRAFT_CLI=str(launcher), FAKE_LOG=str(self.log), WS_ROOT=str(self.root))
        self.work = self.root / "work" / "p" / "working" / "b" / "dwg"
        self.work.mkdir(parents=True)
        self.dwg = self.work / "a.dwg"
        self.dwg.write_bytes(b"x")

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def calls(self):
        return [json.loads(l) for l in self.log.read_text(encoding="utf-8").splitlines()]


@unittest.skipIf(os.name == "nt", "假 CLI 的 .cmd 包裝會改寫引號；Windows 上以真的 cadcraft-cli 驗收")
class RunTests(Base):
    def test_cmd_uses_equals_form(self):
        self.assertEqual(cc.cmd("-xref", option="bind"), '--cmd=-xref {"option": "bind"}')
        self.assertEqual(cc.cmd("zoom"), "--cmd=zoom")

    def test_error_in_stdout_raises(self):
        with self.assertRaises(cc.CadcraftError) as e:
            cc.run(self.dwg, [cc.cmd("layout.set", name="Model"), cc.cmd("boom")])
        self.assertIn("no such command", str(e.exception))

    def test_read_only_run_does_not_save(self):
        got = cc.run(self.dwg, [cc.cmd("layout.set", name="Model")])
        self.assertEqual(got[0]["command"], "layout.set")
        self.assertNotIn("--save", self.calls()[-1])

    def test_batches_restore_state_and_continue_from_saved_file(self):
        out = self.work / "b.dwg"
        cmds = [cc.cmd("line", n=i) for i in range(10)]
        cc.run(self.dwg, cmds, save=out, restore=[cc.cmd("layer.current", name="L")], limit=80)
        runs = [c for c in self.calls() if c[0] == "run"]
        self.assertGreater(len(runs), 1)
        self.assertEqual(runs[0][1], str(self.dwg))
        for later in runs[1:]:
            self.assertEqual(later[1], str(out))
            self.assertTrue(later[2].startswith("--cmd=layer.current"))
        sent = [c for r in runs for c in r if c.startswith("--cmd=line")]
        self.assertEqual(len(sent), 10)

    def test_batching_without_save_is_refused(self):
        with self.assertRaises(cc.CadcraftError):
            cc.run(self.dwg, [cc.cmd("line", n=i) for i in range(10)], limit=80)

    def test_raw_is_read_only(self):
        raw = self.root / "work" / "p" / "raw" / "dwg"
        raw.mkdir(parents=True)
        src = raw / "s.dwg"
        src.write_bytes(b"x")
        with self.assertRaises(cc.CadcraftError):
            cc.run(src, [cc.cmd("line")], save=src)
        with self.assertRaises(cc.CadcraftError):
            cc.run(self.dwg, [cc.cmd("line")], save=raw / "new.dwg")
        cc.run(src, [cc.cmd("layout.set", name="Model")])   # 唯讀可以

    def test_output_is_not_overwritten(self):
        outdir = self.root / "work" / "p" / "output" / "20260101_x"
        outdir.mkdir(parents=True)
        done = outdir / "a_v01.dwg"
        done.write_bytes(b"x")
        with self.assertRaises(cc.CadcraftError):
            cc.run(self.dwg, [cc.cmd("line")], save=done)
        with self.assertRaises(cc.CadcraftError):
            cc.run(done, [cc.cmd("line")], save=done)      # 就地改已交付的檔案也不行
        self.assertEqual(cc.next_version(done).name, "a_v02.dwg")
        cc.run(self.dwg, [cc.cmd("line")], save=cc.next_version(done))

    def test_catalog_is_cached_per_version_and_searchable(self):
        self.assertEqual([e["id"] for e in cc.find(["plot"])], ["plot"])
        cc.find(["xref"])
        self.assertEqual(sum(1 for c in self.calls() if c[0] == "commands"), 1)
        self.assertTrue((self.root / ".runtime" / "cadcraft" / "catalog-cadcraft-cli_9.9.9.json").is_file())

    def test_shapes_query_is_read_only_and_passes_filters(self):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cc.main(["shapes", str(self.dwg), "--layer", "A", "--window", "0", "0", "10", "5"])
        self.assertEqual(code, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["shapes"][0]["area"], 12.5)
        self.assertIn('"window": [[0.0, 0.0], [10.0, 5.0]]', out["asked"])
        self.assertNotIn("--save", self.calls()[-1])

    def test_query_without_answer_is_an_error(self):
        self.assertEqual(cc.main(["texts", str(self.dwg)]), 1)

    def test_missing_cli_is_reported(self):
        os.environ["CADCRAFT_CLI"] = str(self.root / "nope.exe")
        with self.assertRaises(cc.CadcraftError):
            cc.find_cli()


class PureTests(unittest.TestCase):
    def test_jsonl_skips_noise_and_bom(self):
        self.assertEqual(cc.jsonl('﻿{"a": 1}\nnoise\n[1]\n'), [{"a": 1}, [1]])

    def test_errors_in(self):
        self.assertEqual(len(cc.errors_in([{"ok": 1}, {"error": "x"}, "s"])), 1)


if __name__ == "__main__":
    unittest.main()
