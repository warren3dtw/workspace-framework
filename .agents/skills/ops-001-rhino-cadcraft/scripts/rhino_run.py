# 需要外部軟體
"""通用的載入程式：把專案或技能裡的一支 Rhino 腳本送進 slot 執行，並替它做三件每次都要做的事。

1. 送出前核對 slot 的標記（專案、agent）：文件不是自己的、或送錯 slot 就停。只讀取的腳本設 readonly 可以跳過。
2. 腳本出錯時把錯誤印成一列 JSON（附 traceback），不會變成空回傳。
3. 兩種腳本都能送：新的寫法用大寫變數（vars），舊的寫法是改腳本開頭的參數區（override，等於把「NAME = 值」那一行換掉）。

在 Rhino MCP 的 run_python 送：

    import os
    os.environ["WS_ROOT"] = r"<repo 根目錄>"
    RUN = {"script": "work/<專案>/working/<日期_內容>/script/s01_xxx.py",    # 或 skills/<代號>/scripts/xxx.py
           "project": "<專案代號>", "agent": "main",
           "readonly": False,                       # True：只讀取、不改 slot 的文件，不核對標記
           "vars": {"STAGE": "3F", "OUT": "work/..."},          # 設進腳本的全域變數
           "override": {"FLOOR": "3F", "DRY_RUN": True}}        # 舊寫法：換掉腳本裡「FLOOR = …」這一行
    p = os.path.join(os.environ["WS_ROOT"], "skills/ops-001-rhino-cadcraft/scripts/rhino_run.py")
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"))

腳本自己印結果（最後一列 JSON）。這支載入程式成功時不另外印東西，失敗才印 {"ok": false, ...}。
腳本裡可以用：__rhino_doc__（slot 的文件）、WS_ROOT、__file__（腳本的完整路徑）。
"""
import json
import os
import re
import sys
import traceback


def _rhino_run(g):
    cfg = g.get("RUN") or {}
    doc = g.get("__rhino_doc__")
    if doc is None:
        raise RuntimeError("沒有 __rhino_doc__：要在 Rhino MCP 的 run_python 裡執行")
    root = os.environ.get("WS_ROOT") or ""
    if not os.path.isfile(os.path.join(root, "workspace.json")):
        raise RuntimeError("WS_ROOT 沒有設，或不是 repo 根目錄")
    here = os.path.join(root, "skills", "ops-001-rhino-cadcraft", "scripts")
    if here not in sys.path:
        sys.path.insert(0, here)
    import importlib
    import rhino_slot
    importlib.reload(rhino_slot)
    if not cfg.get("script"):
        raise RuntimeError("RUN 要有 script")
    if not cfg.get("readonly"):
        if not cfg.get("project"):
            raise RuntimeError("RUN 要有 project（只讀取的腳本設 readonly: True）")
        rhino_slot.check(doc, cfg["project"], cfg.get("agent") or None)
    path = os.path.normpath(os.path.join(root, cfg["script"]))
    with open(path, encoding="utf-8") as f:
        src = f.read()
    for name, value in (cfg.get("override") or {}).items():
        line = "%s = %r" % (name, value)
        src, n = re.subn(r"^%s = .*$" % re.escape(name), lambda m: line, src, count=1, flags=re.M)
        if n != 1:
            raise RuntimeError("override：腳本裡找不到「%s = …」這一行" % name)
    ns = {"__rhino_doc__": doc, "__name__": "__main__", "__file__": path, "WS_ROOT": root}
    ns.update(cfg.get("vars") or {})
    exec(compile(src, path, "exec"), ns)


try:
    _rhino_run(globals())
except Exception as _e:
    print(json.dumps({"ok": False, "script": (globals().get("RUN") or {}).get("script"),
                      "error": "%s: %s" % (type(_e).__name__, _e), "traceback": traceback.format_exc()[-2500:]},
                     ensure_ascii=False))
