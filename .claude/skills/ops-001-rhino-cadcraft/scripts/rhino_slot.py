# 需要外部軟體
"""自己的 Rhino slot：寫標記、核對標記、重置、載入 3dm、另存新版本、把自己負責的圖層匯出成零件檔、把零件檔併進來。

只用 Rhino SDK（RhinoCommon），不下 Rhino 指令。在 Rhino MCP 的 run_python 裡用載入程式執行：

    import os
    os.environ["WS_ROOT"] = r"<repo 根目錄>"
    ACTION = "load"                       # claim｜check｜whoami｜reset｜load｜save｜export｜merge
    PROJECT = "<專案代號>"
    AGENT = "main"                        # 這個 slot 是哪個 agent 的：main，或主 agent 分給子 agent 的 sub-1、sub-2…
    SOURCE = "work/<專案>/working/<日期_內容>/3dm/<檔名>.3dm"   # load 用；相對於 repo 根目錄
    DISCARD = False                       # load／reset：slot 原本的內容有沒存的修改時，確認存過了才設 True
    OUT = "work/<專案>/working/<日期_內容>/3dm/<新檔名>.3dm"     # save、export 用；已經存在就拒絕
    NOTES = "這一版做了什麼"               # save 用，寫進文件的 Notes
    LAYER_RE = "^50_設備::3F"             # export 用：這個 agent 負責的圖層（正規表示式，比對完整圖層路徑）
    PARTS = ["work/<專案>/working/<日期_內容>/3dm/part_sub-1.3dm", ...]   # merge 用
    p = os.path.join(os.environ["WS_ROOT"], "skills/ops-001-rhino-cadcraft/scripts/rhino_slot.py")
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"))

動作：
- claim   在 slot 的文件寫入標記（專案、agent、來源檔）。新開的 slot 做一次。
- whoami  回傳這個 Rhino 的 PID 和標記（唯讀）。router 會把 slot 改名、改列成 adopted；認自己的 slot 看 PID 和標記，不看名稱。
- check   核對標記還在、是這個專案、是這個 agent 的。改 slot 文件的腳本開頭都要做；不符就停，代表使用者在這個視窗
          開了別的檔，或送錯 slot。別的腳本可以 import 這個檔案後呼叫 check(doc, project, agent)。
- reset   把 slot 重置成空白文件（鎖定、隱藏的物件和圖層一併處理，清掉復原紀錄）。
- load    reset 之後把 SOURCE 帶進來（單位、公差、圖層、block、物件、Named View、Notes），寫標記，核對和檔案相同。
- save    把 slot 目前的文件另存成新檔（不改 slot 的檔名、不覆寫），讀回核對件數，回傳 SHA256。這是備份；工作還是在畫面上做。
- export  子 agent 用：把 LAYER_RE 圖層上的物件（含隱藏、鎖定）存成零件檔，給主 agent 合併。
- merge   主 agent 用：把零件檔一個一個匯進來，逐檔核對多出來的件數等於零件檔的件數；同一個零件檔不會併兩次。

結果印成一列 JSON；出錯時 ok 是 false，附 traceback，不會看起來像空回傳。
"""
import hashlib
import json
import os
import re
import traceback

import Rhino

MARK = "ws_slot"          # 文件字串表的區段名稱
MARK_KEYS = ("project", "agent", "source", "objects", "merged")


def ws_root():
    for start in (os.environ.get("WS_ROOT"), os.getcwd()):
        d = os.path.abspath(start) if start else None
        while d:
            if os.path.isfile(os.path.join(d, "workspace.json")):
                return d
            d = None if os.path.dirname(d) == d else os.path.dirname(d)
    raise RuntimeError("找不到 repo 根目錄：設環境變數 WS_ROOT")


def all_objects(doc):
    """所有物件，含隱藏、鎖定，以及關閉、鎖定圖層上的。預設的列舉不含隱藏物件。"""
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = True
    s.LockedObjects = True
    s.DeletedObjects = False
    s.IncludeLights = True
    s.IncludeGrips = False
    return list(doc.Objects.GetObjectList(s))


def by_type(objs):
    out = {}
    for o in objs:
        k = str(o.ObjectType)
        out[k] = out.get(k, 0) + 1
    return out


def delete_all(doc, objs):
    """刪除物件，不管它是不是隱藏、鎖定，或在鎖定、關閉的圖層上。回傳刪不掉的件數。"""
    failed = 0
    for o in objs:
        if not doc.Objects.Delete(o, True, True):      # quiet、ignoreModes
            failed += 1
    return failed


def layer_count(doc):
    return sum(1 for l in doc.Layers if l is not None and not l.IsDeleted)


def layer_paths(doc):
    return set(l.FullPath for l in doc.Layers if l is not None and not l.IsDeleted)


def read_mark(doc):
    out = {}
    for key in MARK_KEYS:
        v = doc.Strings.GetValue(MARK, key)
        if v:
            out[key] = v
    return out


def claim(doc, project, source="", objects=None, agent=""):
    doc.Strings.SetString(MARK, "project", project)
    doc.Strings.SetString(MARK, "agent", agent or "main")
    doc.Strings.SetString(MARK, "source", source or "")
    if objects is not None:
        doc.Strings.SetString(MARK, "objects", str(objects))
    return read_mark(doc)


def check(doc, project, agent=None):
    """標記不見、不是這個專案的、或不是這個 agent 的 slot 就丟例外。改 slot 文件之前呼叫。"""
    mark = read_mark(doc)
    if mark.get("project") == project and agent and mark.get("agent", "main") != agent:
        raise RuntimeError("這個 slot 是 agent「%s」的，不是「%s」的：送錯 slot 了。停止，不送修改。" % (mark.get("agent", "main"), agent))
    if mark.get("project") != project:
        raise RuntimeError(
            "這個 slot 的文件不是自己的：標記 %s，文件「%s」（%s），%d 件。停止，不送修改；問使用者是不是在這個視窗開了別的檔。"
            % (mark or "沒有", doc.Name or "未命名", doc.Path or "沒有路徑", len(all_objects(doc))))
    return mark


def reset(doc, discard=False):
    """重置成空白文件。有沒存的修改而且 discard 不是 True 時拒絕。"""
    before = len(all_objects(doc))
    if before and doc.Modified and not discard:
        raise RuntimeError(
            "slot 裡有 %d 件，而且有沒存的修改。先另存新版本，確認存過了再帶 DISCARD=True 重送。" % before)
    doc.Views.RedrawEnabled = False
    try:
        for layer in list(doc.Layers):
            if layer is None or layer.IsDeleted:
                continue
            if layer.IsLocked or not layer.IsVisible:
                layer.IsLocked = False
                layer.SetPersistentLocking(False)
                layer.IsVisible = True
                layer.SetPersistentVisibility(True)
                doc.Layers.Modify(layer, layer.Index, True)
        failed = delete_all(doc, all_objects(doc))
        blocks = 0
        for d in list(doc.InstanceDefinitions):
            if d is not None and not d.IsDeleted and doc.InstanceDefinitions.Delete(d.Index, True, True):
                blocks += 1
        for i in range(doc.Groups.Count - 1, -1, -1):
            doc.Groups.Delete(i)
        views = doc.NamedViews.Count
        for i in range(views - 1, -1, -1):
            doc.NamedViews.Delete(i)
        keep = doc.Layers.FindByFullPath("Default", -1)
        if keep < 0:
            keep = doc.Layers.Add("Default", System_Color_Black())
        doc.Layers.SetCurrentLayerIndex(keep, True)
        layers = 0
        for layer in sorted((l for l in doc.Layers if l is not None and not l.IsDeleted),
                            key=lambda l: -len(l.FullPath)):          # 子圖層先刪
            if layer.Index != keep and doc.Layers.Purge(layer.Index, True):
                layers += 1
        doc.Notes = ""
        for key in MARK_KEYS:
            doc.Strings.Delete(MARK, key)
        doc.ClearUndoRecords(True)
    finally:
        doc.Views.RedrawEnabled = True
    left = len(all_objects(doc))
    if failed or left:
        raise RuntimeError("重置後還有 %d 件（刪不掉 %d 件）" % (left, failed))
    doc.Modified = False
    return {"deleted": before, "blocks": blocks, "named_views": views, "layers_removed": layers,
            "objects_left": left, "layers_left": layer_count(doc)}


def System_Color_Black():
    import System
    return System.Drawing.Color.Black


def load(doc, project, source, discard=False, agent=""):
    """重置 slot，把 source（相對於 repo 根目錄）帶進來，寫標記，核對。"""
    path = os.path.normpath(os.path.join(ws_root(), source))
    if not os.path.isfile(path):
        raise RuntimeError("找不到檔案：" + source)
    result = {"source": source, "reset": reset(doc, discard)}
    leftover = layer_paths(doc)          # 重置後刪不掉的圖層（Default、外掛的內建圖層）

    src = Rhino.RhinoDoc.OpenHeadless(path)
    if src is None:
        raise RuntimeError("打不開 " + source)
    try:
        objs = all_objects(src)
        src_layers = layer_paths(src)
        expected = {"objects": len(objs), "by_type": by_type(objs), "layers": layer_count(src),
                    "units": str(src.ModelUnitSystem), "abs_tolerance": src.ModelAbsoluteTolerance}
        doc.ModelUnitSystem = src.ModelUnitSystem            # 空白文件，換單位不會縮放物件
        doc.ModelAbsoluteTolerance = src.ModelAbsoluteTolerance
        doc.ModelRelativeTolerance = src.ModelRelativeTolerance
        doc.ModelAngleToleranceRadians = src.ModelAngleToleranceRadians
        notes = src.Notes or ""
        named = [src.NamedViews[i] for i in range(src.NamedViews.Count)]
        view_names = [v.Name for v in named]
    finally:
        del objs
    doc.Views.RedrawEnabled = False
    try:
        if not doc.Import(path):                             # SDK 的匯入，不是 Rhino 指令
            raise RuntimeError("匯入失敗：" + source)
        have = set(doc.NamedViews[i].Name for i in range(doc.NamedViews.Count))
        for v in named:                                      # 匯入不會帶 Named View
            if v.Name not in have:
                doc.NamedViews.Add(v)
        doc.Notes = notes
    finally:
        doc.Views.RedrawEnabled = True
        src.Dispose()

    objs = all_objects(doc)
    actual = {"objects": len(objs), "by_type": by_type(objs), "layers": layer_count(doc),
              "units": str(doc.ModelUnitSystem), "abs_tolerance": doc.ModelAbsoluteTolerance,
              "named_views": doc.NamedViews.Count}
    result["expected"] = dict(expected, named_views=len(view_names))
    result["actual"] = actual
    problems = []
    for key in ("objects", "by_type", "units", "abs_tolerance"):
        if expected[key] != actual[key]:
            problems.append("%s：檔案 %s，slot %s" % (key, expected[key], actual[key]))
    now = layer_paths(doc)
    missing = sorted(src_layers - now)
    extra = sorted(now - src_layers - leftover)      # 重置留下的圖層不算多出來的
    result["layers_kept_from_reset"] = sorted(leftover - src_layers)
    if missing or extra:
        problems.append("layers：檔案有、slot 沒有 %s；slot 多出 %s" % (missing[:5], extra[:5]))
    if actual["named_views"] != len(view_names):
        problems.append("named_views：檔案 %s，slot %s" % (len(view_names), actual["named_views"]))
    result["problems"] = problems
    result["mark"] = claim(doc, project, source, actual["objects"], agent)
    doc.ClearUndoRecords(True)
    doc.Modified = False
    doc.Views.Redraw()
    if problems:
        raise RuntimeError("載入後和檔案不同：" + "；".join(problems))
    return result


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _target(rel):
    """寫檔前的檢查：不寫進 raw/，不覆寫已存在的檔案。"""
    path = os.path.normpath(os.path.join(ws_root(), rel))
    if "/raw/" in path.replace("\\", "/").lower():
        raise RuntimeError("不寫進 raw/：" + rel)
    if os.path.exists(path):
        raise RuntimeError("檔案已存在，用新的版本號：" + rel)
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    return path


def _count_file(path):
    f = Rhino.RhinoDoc.OpenHeadless(path)
    if f is None:
        raise RuntimeError("讀不回 " + path)
    try:
        objs = all_objects(f)
        return len(objs), by_type(objs)
    finally:
        f.Dispose()


def save(doc, out, notes=""):
    """另存新版本（備份）：不改 slot 的檔名，寫完讀回核對件數。"""
    path = _target(out)
    if notes:
        doc.Notes = notes
    n = len(all_objects(doc))
    if not doc.WriteFile(path, Rhino.FileIO.FileWriteOptions()):
        raise RuntimeError("存檔失敗：" + out)
    back, types = _count_file(path)
    if back != n:
        raise RuntimeError("讀回 %d 件，slot 是 %d 件：%s" % (back, n, out))
    return {"out": out, "objects": n, "by_type": types, "sha256": _sha256(path), "mb": round(os.path.getsize(path) / 1048576.0, 1)}


def export_part(doc, layer_re, out):
    """把 layer_re 圖層上的物件存成零件檔，給主 agent 合併。含隱藏、鎖定的物件。"""
    rx = re.compile(layer_re)
    picked = [o for o in all_objects(doc) if rx.search(doc.Layers[o.Attributes.LayerIndex].FullPath)]
    if not picked:
        raise RuntimeError("LAYER_RE「%s」沒有對到任何物件" % layer_re)
    path = _target(out)
    doc.Views.RedrawEnabled = False
    try:
        doc.Objects.UnselectAll()
        hidden = [o.Id for o in picked if o.IsHidden]           # 隱藏的物件選不到、不會被寫出去：先顯示，寫完再藏回去
        for i in hidden:
            doc.Objects.Show(i, True)
        for o in picked:
            doc.Objects.FindId(o.Id).Select(True, False, True, True, True, True)   # 鎖定、關閉圖層上的也選得到
        opts = Rhino.FileIO.FileWriteOptions()
        opts.WriteSelectedObjectsOnly = True
        ok = doc.WriteFile(path, opts)
    finally:
        doc.Objects.UnselectAll()
        for i in hidden:
            doc.Objects.Hide(i, True)
        doc.Views.RedrawEnabled = True
    if not ok:
        raise RuntimeError("匯出失敗：" + out)
    back, types = _count_file(path)
    if back != len(picked):
        raise RuntimeError("零件檔讀回 %d 件，選到的是 %d 件" % (back, len(picked)))
    layers = sorted(set(doc.Layers[o.Attributes.LayerIndex].FullPath for o in picked))
    return {"out": out, "objects": back, "by_type": types, "layers": layers[:30], "sha256": _sha256(path)}


def merge_parts(doc, parts):
    """把零件檔一個一個匯進 slot，逐檔核對。同一個零件檔（看 SHA256）不會併兩次。"""
    done = [x for x in (doc.Strings.GetValue(MARK, "merged") or "").split(",") if x]
    results = []
    for rel in parts:
        path = os.path.normpath(os.path.join(ws_root(), rel))
        if not os.path.isfile(path):
            raise RuntimeError("找不到零件檔：" + rel)
        digest = _sha256(path)
        if digest[:16] in done:
            results.append({"part": rel, "skipped": "已經併過"})
            continue
        expect, types = _count_file(path)
        before = len(all_objects(doc))
        doc.Views.RedrawEnabled = False
        try:
            if not doc.Import(path):
                raise RuntimeError("匯入失敗：" + rel)
        finally:
            doc.Views.RedrawEnabled = True
        added = len(all_objects(doc)) - before
        if added != expect:
            raise RuntimeError("%s：零件檔 %d 件，併進來多了 %d 件。停止，不往下併。" % (rel, expect, added))
        done.append(digest[:16])
        doc.Strings.SetString(MARK, "merged", ",".join(done))
        results.append({"part": rel, "added": added, "by_type": types})
    doc.Views.Redraw()
    return {"parts": results, "objects": len(all_objects(doc))}


def _main(g):
    doc = g.get("__rhino_doc__")
    if doc is None:
        raise RuntimeError("沒有 __rhino_doc__：要在 Rhino MCP 的 run_python 裡執行")
    action = g.get("ACTION")
    project = g.get("PROJECT") or ""
    agent = g.get("AGENT") or ""
    if action in ("claim", "check", "load", "save", "export", "merge") and not project:
        raise RuntimeError("要設 PROJECT")
    if action == "claim":
        return {"mark": claim(doc, project, g.get("SOURCE") or "", len(all_objects(doc)), agent)}
    if action == "check":
        return {"mark": check(doc, project, agent or None), "objects": len(all_objects(doc))}
    if action == "whoami":
        import System
        return {"pid": System.Diagnostics.Process.GetCurrentProcess().Id, "mark": read_mark(doc),
                "objects": len(all_objects(doc)), "modified": bool(doc.Modified), "name": doc.Name or "未命名"}
    if action == "reset":
        return reset(doc, bool(g.get("DISCARD")))
    if action == "load":
        return load(doc, project, g.get("SOURCE") or "", bool(g.get("DISCARD")), agent)
    if action in ("save", "export", "merge"):
        check(doc, project, agent or None)
    if action == "save":
        return save(doc, g.get("OUT") or "", g.get("NOTES") or "")
    if action == "export":
        return export_part(doc, g.get("LAYER_RE") or "", g.get("OUT") or "")
    if action == "merge":
        return merge_parts(doc, g.get("PARTS") or [])
    raise RuntimeError("ACTION 要是 claim、check、whoami、reset、load、save、export 或 merge")


if globals().get("ACTION"):
    try:
        print(json.dumps({"ok": True, "action": globals().get("ACTION"), "result": _main(globals())},
                         ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "action": globals().get("ACTION"),
                          "error": "%s: %s" % (type(e).__name__, e),
                          "traceback": traceback.format_exc()[-2000:]}, ensure_ascii=False))
