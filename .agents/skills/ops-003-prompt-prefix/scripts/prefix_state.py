# 需要外部軟體
"""提示詞開頭 Sel、Check 用的腳本。在 Rhino MCP 的 run_python 裡、經 ops-001 的 rhino_run.py 送出（readonly：不改 slot 的文件）。

    RUN = {"script": "skills/ops-003-prompt-prefix/scripts/prefix_state.py", "readonly": True,
           "vars": {"ACTION": "sel", "PROJECT": "<專案>", "AGENT": "main"}}

ACTION：
- sel    讀 slot 目前的選取：件數、每件的 ID、名稱、圖層、類型、外框、體積。
- snap   把 slot 現在的樣子記成快照（基準）。agent 自己載入檔案、改完模型之後做。
- check  拿 slot 現在的樣子和快照比，列出使用者手動調整了什麼；寫報告（OUT），再把快照更新成現在的樣子
         （UPDATE=False 就不更新）。沒有快照時，改和標記裡的來源檔比（baseline 會寫 "source"）。

其他參數：OUT 報告 JSON 的位置（相對 repo 根目錄，check 用）；VOL_MAX 物件數超過這個就不算體積（預設 5000）。
快照放在 `.runtime/rhino-mcp/snapshots/<專案>__<agent>.json`，是本機狀態，不進 git。
"""
import json
import os
import sys
import time
import zlib

sys.path.insert(0, os.path.join(WS_ROOT, "skills", "ops-001-rhino-cadcraft", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rhino_common as rc  # noqa: E402
import rhino_slot  # noqa: E402
import snapshot_diff as sd  # noqa: E402
import importlib  # noqa: E402
importlib.reload(sd)
import Rhino  # noqa: E402

G = Rhino.Geometry
ACTION = globals().get("ACTION", "sel")
PROJECT = globals().get("PROJECT", "")
AGENT = globals().get("AGENT", "main")
OUT = globals().get("OUT", "")
UPDATE = globals().get("UPDATE", True)
VOL_MAX = int(globals().get("VOL_MAX", 5000))


def snap_path():
    if not PROJECT:
        raise RuntimeError("要給 PROJECT")
    return os.path.join(WS_ROOT, ".runtime", "rhino-mcp", "snapshots", "%s__%s.json" % (PROJECT, AGENT))


def volume(g):
    b = g if isinstance(g, G.Brep) else (g.ToBrep() if isinstance(g, G.Extrusion) else None)
    if b is not None and b.IsSolid:
        return abs(b.GetVolume())
    if isinstance(g, G.Mesh) and g.IsClosed:
        return abs(g.Volume())
    return None


def faces(g):
    if isinstance(g, G.Brep):
        return g.Faces.Count
    if isinstance(g, G.Mesh):
        return g.Faces.Count
    return None


def one(doc, o, with_vol):
    g = o.Geometry
    bb = g.GetBoundingBox(True)
    a = o.Attributes
    keys = a.GetUserStrings()
    ut = sorted((k, a.GetUserString(k) or "") for k in keys.AllKeys) if keys is not None and keys.Count else []
    return {"type": str(o.ObjectType), "layer": doc.Layers[a.LayerIndex].FullPath, "name": a.Name or "",
            "hidden": bool(o.IsHidden), "locked": bool(o.IsLocked), "crc": int(g.DataCRC(0)),
            "bb": [round(v, 3) for v in (bb.Min.X, bb.Min.Y, bb.Min.Z, bb.Max.X, bb.Max.Y, bb.Max.Z)] if bb.IsValid else None,
            "vol": volume(g) if with_vol else None, "faces": faces(g),
            "ut": zlib.crc32(json.dumps(ut, ensure_ascii=False).encode("utf-8"))}


def snapshot(doc, source):
    objs = rc.all_objects(doc)
    with_vol = len(objs) <= VOL_MAX
    return {"project": PROJECT, "agent": AGENT, "source": source, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "with_volume": with_vol, "objects": {str(o.Id): one(doc, o, with_vol) for o in objs},
            "layers": sorted(rhino_slot.layer_paths(doc))}


def write(path, data):
    d = os.path.dirname(path)
    if not os.path.isdir(d):
        os.makedirs(d)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def mark_source(doc):
    return doc.Strings.GetValue(rhino_slot.MARK, "source") or ""


def do_sel(doc):
    rows = []
    for o in doc.Objects.GetSelectedObjects(False, False):
        r = one(doc, o, True)
        bb = r.pop("bb")
        r.pop("crc"), r.pop("ut")
        r["id"] = str(o.Id)
        r["size"] = [round(bb[3] - bb[0], 1), round(bb[4] - bb[1], 1), round(bb[5] - bb[2], 1)] if bb else None
        r["min"] = [round(v, 1) for v in bb[:3]] if bb else None
        r["vol_m3"] = round(r.pop("vol") / 1e9, 5) if r["vol"] is not None else None
        rows.append(r)
    by_layer = {}
    for r in rows:
        by_layer[r["layer"]] = by_layer.get(r["layer"], 0) + 1
    return {"action": "sel", "n": len(rows), "by_layer": by_layer, "selected": rows[:200], "truncated": len(rows) > 200}


def do_snap(doc):
    s = snapshot(doc, mark_source(doc))
    write(snap_path(), s)
    return {"action": "snap", "objects": len(s["objects"]), "layers": len(s["layers"]), "with_volume": s["with_volume"],
            "time": s["time"]}


def do_check(doc):
    p = snap_path()
    now = snapshot(doc, mark_source(doc))
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            base = json.load(f)
        baseline = "snapshot %s" % base.get("time")
    else:
        src = mark_source(doc)
        if not src or not os.path.isfile(os.path.join(WS_ROOT, src)):
            raise RuntimeError("沒有快照，標記裡也沒有來源檔可以比：先做 snap")
        d = Rhino.RhinoDoc.OpenHeadless(os.path.join(WS_ROOT, src))
        try:
            base = snapshot(d, src)
        finally:
            d.Dispose()
        baseline = "source %s" % src
    res = sd.diff(base, now)
    res.update({"action": "check", "baseline": baseline, "time": now["time"], "project": PROJECT, "agent": AGENT})
    if OUT:
        out = os.path.join(WS_ROOT, OUT)
        if os.path.exists(out):
            raise RuntimeError("OUT 已經存在，不覆寫：%s" % OUT)
        write(out, res)
        res["report"] = OUT
    if UPDATE:
        write(p, now)
        res["snapshot_updated"] = True
    # 回傳時每一類最多列 60 筆，完整的在報告檔
    short = dict(res)
    for k, v in res.items():
        if isinstance(v, list) and len(v) > 60:
            short[k] = v[:60]
            short.setdefault("truncated", []).append(k)
    return short


def main(doc):
    if ACTION == "sel":
        return do_sel(doc)
    if ACTION == "snap":
        return do_snap(doc)
    if ACTION == "check":
        return do_check(doc)
    raise RuntimeError("ACTION 只能是 sel、snap、check")


rc.emit(main, __rhino_doc__)
