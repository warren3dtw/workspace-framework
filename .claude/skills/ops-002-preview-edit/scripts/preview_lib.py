# 需要外部軟體
"""預覽作業的共用函式（在 Rhino MCP 的 run_python 裡、經 ops-001 的 rhino_run.py 執行）。

原則：要改模型時，原物件一律不動；把「改完的樣子」做成預覽物件放在 `90_預覽::<主題>`，
分色、只顯示相關物件並選取，給使用者確認；確認後才套用到原物件，最後清掉預覽、恢復顯示。

    import os, sys
    sys.path.insert(0, os.path.join(WS_ROOT, "skills", "ops-002-preview-edit", "scripts"))
    import preview_lib as pv

    pv.save_display(doc, "work/<專案>/working/<日期_內容>/data/<主題>_display.json")   # 先記顯示狀態
    pv.clear(doc, "W04_開口")                                                      # 重做前清掉同主題的舊預覽
    gid = pv.add(doc, brep, "W04_開口", "左側板", (70, 130, 200), {"來源": "W04"})
    pv.show_only(doc, [gid] + related_ids); pv.select(doc, [gid]); pv.zoom(doc, [gid])
    ...使用者確認後套用...
    pv.clear(doc, "W04_開口"); pv.restore_display(doc, ".../<主題>_display.json")
"""
import json
import os

import Rhino
import System

ROOT = "90_預覽"
NAME_PREFIX = "預覽_"
PALETTE = [(70, 130, 200), (70, 170, 120), (230, 160, 40), (200, 80, 160), (120, 100, 200), (200, 200, 60)]


def _ws(rel):
    root = os.environ.get("WS_ROOT") or ""
    return os.path.normpath(os.path.join(root, rel))


def _all(doc):
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = True
    s.LockedObjects = True
    s.IncludeLights = False
    s.IncludeGrips = False
    return list(doc.Objects.GetObjectList(s))


def layer_path(topic):
    return ROOT + "::" + topic


def ensure_layer(doc, topic, color=(120, 120, 120)):
    """建立（或找到）`90_預覽::<topic>`，並確定它和上層都開著。回傳圖層索引。"""
    parent = None
    idx = -1
    parts = layer_path(topic).split("::")
    for i, part in enumerate(parts):
        full = "::".join(parts[: i + 1])
        idx = doc.Layers.FindByFullPath(full, -1)
        if idx < 0:
            L = Rhino.DocObjects.Layer()
            L.Name = part
            L.Color = System.Drawing.Color.FromArgb(*color)
            if parent is not None:
                L.ParentLayerId = doc.Layers[parent].Id
            idx = doc.Layers.Add(L)
        L = doc.Layers[idx]
        if not L.IsVisible:
            L.IsVisible = True
            L.CommitChanges()
        parent = idx
    return idx


def add(doc, geom, topic, label, color=None, meta=None, index=0):
    """加一件預覽物件。名稱＝`預覽_<label>`，物件顏色＝color（沒給就照調色盤），User Text 記 meta 和「預覽」。"""
    li = ensure_layer(doc, topic)
    a = Rhino.DocObjects.ObjectAttributes()
    a.LayerIndex = li
    a.Name = NAME_PREFIX + label
    a.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
    a.ObjectColor = System.Drawing.Color.FromArgb(*(color or PALETTE[index % len(PALETTE)]))
    a.SetUserString("預覽", "提案，未套用（%s）" % topic)
    for k, v in (meta or {}).items():
        a.SetUserString(str(k), str(v))
    if isinstance(geom, Rhino.Geometry.Brep):
        gid = doc.Objects.AddBrep(geom, a)
    else:
        gid = doc.Objects.Add(geom, a)
    if gid == System.Guid.Empty:
        raise RuntimeError("預覽物件加不進去：" + label)
    return gid


def preview_objects(doc, topic):
    path = layer_path(topic)
    return [o for o in _all(doc) if doc.Layers[o.Attributes.LayerIndex].FullPath == path
            and (o.Attributes.Name or "").startswith(NAME_PREFIX)]


def clear(doc, topic):
    """刪掉這個主題的預覽物件（只刪預覽圖層上、名稱 `預覽_` 開頭的）。回傳刪掉的件數。"""
    n = 0
    for o in preview_objects(doc, topic):
        if o.IsHidden:
            doc.Objects.Show(o.Id, True)
        if o.IsLocked:
            doc.Objects.Unlock(o.Id, True)
        n += 1 if doc.Objects.Delete(o.Id, True) else 0
    return n


def save_display(doc, rel, overwrite=False):
    """把目前看得到的物件 ID 和選取記進 rel（相對 repo 根目錄）。已存在時不覆寫（除非 overwrite），回傳 False。"""
    path = _ws(rel)
    if os.path.exists(path) and not overwrite:
        return False
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    objs = _all(doc)
    data = {"visible": [str(o.Id) for o in objs if not o.IsHidden],
            "all": [str(o.Id) for o in objs],
            "selected": [str(o.Id) for o in doc.Objects.GetSelectedObjects(False, False)]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return True


def restore_display(doc, rel):
    """照 save_display 的紀錄恢復顯示和選取。紀錄裡沒有的新物件（例如套用後新增的）一律顯示。"""
    data = json.load(open(_ws(rel), encoding="utf-8"))
    vis = set(data["visible"])
    known = set(data.get("all", []))         # 舊格式沒有 all：只照 visible 還原
    n = 0
    for o in _all(doc):
        sid = str(o.Id)
        want = sid in vis or (known and sid not in known)   # 記錄之後才出現的物件一律顯示
        if want and o.IsHidden:
            n += 1 if doc.Objects.Show(o.Id, True) else 0
        elif not want and not o.IsHidden:
            n += 1 if doc.Objects.Hide(o.Id, True) else 0
    doc.Objects.UnselectAll()
    for s in data.get("selected", []):
        doc.Objects.Select(System.Guid(s), True)
    doc.Views.Redraw()
    return n


def show_only(doc, ids):
    """只顯示 ids，其餘隱藏（不動圖層開關）。回傳在關閉圖層上、所以看不到的 [(id, 圖層)]，由呼叫端告訴使用者。"""
    keep = set(System.Guid(str(i)) for i in ids)
    off = []
    for o in _all(doc):
        if o.Id in keep:
            L = doc.Layers[o.Attributes.LayerIndex]
            if not L.IsVisible:
                off.append((str(o.Id), L.FullPath))
            if o.IsHidden:
                doc.Objects.Show(o.Id, True)
        elif not o.IsHidden:
            doc.Objects.Hide(o.Id, True)
    doc.Views.Redraw()
    return off


def select(doc, ids):
    doc.Objects.UnselectAll()
    for i in ids:
        doc.Objects.Select(System.Guid(str(i)), True)
    doc.Views.Redraw()


def zoom(doc, ids, pad=1.2):
    bb = Rhino.Geometry.BoundingBox.Empty
    for i in ids:
        o = doc.Objects.FindId(System.Guid(str(i)))
        if o is not None:
            bb.Union(o.Geometry.GetBoundingBox(True))
    if bb.IsValid:
        c = bb.Center
        bb.Transform(Rhino.Geometry.Transform.Scale(c, pad))
        doc.Views.ActiveView.ActiveViewport.ZoomBoundingBox(bb)
    doc.Views.Redraw()


def capture(doc, out_png, size=(1000, 600)):
    """把目前的視窗存成 PNG（給 agent 自己看，確認預覽對了再跟使用者說）。"""
    folder = os.path.dirname(out_png)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    bmp = doc.Views.ActiveView.CaptureToBitmap(System.Drawing.Size(size[0], size[1]))
    bmp.Save(out_png)
    return out_png
