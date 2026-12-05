# 需要外部軟體
"""Rhino 開工預檢：一次呼叫取得後續操作需要的事實，不改文件。

用法：讀這個檔案，把內容傳給 Rhino MCP 的 run_python（帶本專案的 slot）。只讀取，不建立、不修改、不存檔。
回傳一段 JSON：Rhino 版本、文件路徑、單位、公差、是否有未存的修改、物件數（含隱藏和鎖定）、圖層數、block 定義數、slot 的標記。
"""
import json

import Rhino

doc = globals().get("__rhino_doc__")      # Rhino MCP 注入的文件；不用 scriptcontext.doc 或 ActiveDoc
out = {"rhino": str(Rhino.RhinoApp.Version), "has_doc": doc is not None}
if doc is not None:
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = True                # 預設的列舉不含隱藏物件，會以為東西不見了
    s.LockedObjects = True
    s.DeletedObjects = False
    objs = list(doc.Objects.GetObjectList(s))
    kinds = {}
    for o in objs:
        k = str(o.ObjectType)
        kinds[k] = kinds.get(k, 0) + 1
    out.update({
        "path": doc.Path or "",
        "name": doc.Name or "",
        "modified": bool(doc.Modified),
        "units": str(doc.ModelUnitSystem),
        "abs_tolerance": doc.ModelAbsoluteTolerance,
        "angle_tolerance_deg": doc.ModelAngleToleranceDegrees,
        "objects": len(objs),
        "hidden": sum(1 for o in objs if o.IsHidden),
        "locked": sum(1 for o in objs if o.IsLocked),
        "by_type": kinds,
        "layers": sum(1 for l in doc.Layers if not l.IsDeleted),
        "block_definitions": sum(1 for d in doc.InstanceDefinitions if d is not None and not d.IsDeleted),
        "groups": doc.Groups.Count,
        "slot_mark": {"project": doc.Strings.GetValue("ws_slot", "project") or "",
                      "source": doc.Strings.GetValue("ws_slot", "source") or ""},   # rhino_slot.py 寫的標記；空的代表還沒 claim
    })
print(json.dumps(out, ensure_ascii=False))
