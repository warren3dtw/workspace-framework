# 需要外部軟體
"""Rhino 裡用的共用函式：把模型投影成 2D 圖（Make2D）寫成 DWG、把視圖存成圖檔。只用 Rhino SDK。

在專案腳本開頭（腳本用 run_python 執行）：

    import importlib, os, sys
    sys.path.insert(0, os.path.join(os.environ["WS_ROOT"], ".claude", "skills", "ops-001-rhino-cadcraft", "scripts"))
    import rhino_draw_lib as rd; importlib.reload(rd)      # Rhino 會記住舊的模組，改過要 reload

這裡處理掉實測到的問題：
- HiddenLineDrawing 回傳的是 NURBS 曲線，直接寫進 DWG 會變成 SPLINE；直線一律改寫成 LINE。
- 多個視圖排在同一份 DWG 時自動拉開距離，並把每個視圖的位置和範圍寫進報告（JSON），
  排版腳本讀報告，不用自己抄座標。
- 剖面填充的線距用「模型單位的線距」指定，不用猜 Rhino 預設圖樣的倍率。
- 視圖截圖存成檔案再讀，不經 get_viewport_image（大一點就超過回傳上限）。
"""
import hashlib
import json
import math
import os

import Rhino
import Rhino.Geometry as G
import System

VIS = G.HiddenLineDrawingSegment.Visibility
HATCH_BASE = {"Hatch1": 0.125, "Hatch2": 0.125, "Hatch3": 0.125}     # 預設圖樣在倍率 1 時的線距（Hatch1 實測；其餘同系列）


def ws_root():
    """repo 根目錄（有 workspace.json 的資料夾）。Rhino 裡沒有 __file__，先設環境變數 WS_ROOT。"""
    for start in (os.environ.get("WS_ROOT"), os.getcwd()):
        d = os.path.abspath(start) if start else None
        while d:
            if os.path.isfile(os.path.join(d, "workspace.json")):
                return d
            d = None if os.path.dirname(d) == d else os.path.dirname(d)
    raise RuntimeError("找不到 repo 根目錄：設環境變數 WS_ROOT")


def ws(rel):
    return os.path.normpath(os.path.join(ws_root(), rel))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def safe_target(path):
    """寫檔前的檢查：不寫進 raw/，不覆寫已存在的檔案。回傳完整路徑，資料夾不存在就建立。"""
    norm = path.replace("\\", "/").lower()
    if "/raw/" in norm:
        raise RuntimeError("不寫進 raw/：" + path)
    if os.path.exists(path):
        raise RuntimeError("檔案已存在，用新的版本號：" + path)
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    return path


def all_objects(doc):
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = True
    s.LockedObjects = True
    return list(doc.Objects.GetObjectList(s))


def load_solids(doc, layers):
    """指定圖層上的 Brep：[(brep, 圖層完整名稱, 物件名稱)]。含隱藏和鎖定的物件。"""
    out = []
    for o in all_objects(doc):
        layer = doc.Layers[o.Attributes.LayerIndex].FullPath
        if layer in layers and isinstance(o.Geometry, G.Brep):
            out.append((o.Geometry, layer, o.Attributes.Name))
    return out


def hatch_scale(pattern, spacing):
    """讓圖樣的線距等於 spacing（模型單位）的倍率。只有 HATCH_BASE 列出的圖樣算得出來。"""
    if pattern not in HATCH_BASE:
        raise ValueError("不知道 %s 的基本線距：直接給 scale" % pattern)
    return spacing / HATCH_BASE[pattern]


def _view_frame(direction, up):
    right = G.Vector3d.CrossProduct(direction, up)
    right.Unitize()
    return right


def _projected_bbox(bb, right, up):
    xs, ys = [], []
    for c in bb.GetCorners():
        v = G.Vector3d(c)
        xs.append(v * right)
        ys.append(v * up)
    return min(xs), min(ys), max(xs), max(ys)


def make2d(solids, views, target, tol, hatch=None, gap=None, report_path=None, source=None):
    """把 solids 依 views 投影成一份 DWG（模型空間，單位和模型相同），回傳報告。

    solids   load_solids() 的結果。
    views    [{"name": 名稱, "direction": 視線方向, "up": 上方,
               "cut": None 或 (點, 法向)：剖切面，留下法向反方向那一側,
               "hidden": 要畫隱藏線的圖層（預設不畫）}]
    hatch    {圖層: {"pattern": 圖樣名稱, "spacing": 線距 或 "scale": 倍率, "angle": 度}}：剖到的斷面填充
    gap      視圖之間的空隙（模型單位）；預設是最大視圖寬度的三倍，視埠才不會看到隔壁。
    圖層：<材料> 看得到的線、<材料>-CUT 剖到的輪廓、S-HIDN 隱藏線、A-HATCH 填充。
    報告裡每個視圖有 offset（圖面位置 = 投影座標 + offset）和 bbox（圖面上的範圍）。
    """
    hatch = hatch or {}
    target = safe_target(target)
    materials = sorted(set(layer for _, layer, _ in solids))
    bb = G.BoundingBox.Empty
    for g, _, _ in solids:
        bb.Union(g.GetBoundingBox(True))
    frames = []
    for v in views:
        right = _view_frame(v["direction"], v["up"])
        frames.append((right, _projected_bbox(bb, right, v["up"])))
    if gap is None:
        gap = 3.0 * max(f[1][2] - f[1][0] for f in frames)
    out = Rhino.RhinoDoc.CreateHeadless(None)
    report = {"source": source, "target": None, "views": {}, "solids": len(solids),
              "model_bbox": [round(x, 3) for x in (bb.Min.X, bb.Min.Y, bb.Min.Z, bb.Max.X, bb.Max.Y, bb.Max.Z)]}
    try:
        out.ModelUnitSystem = Rhino.UnitSystem.Millimeters
        idx = {}
        for name in materials + [m + "-CUT" for m in materials] + ["S-HIDN", "A-HATCH"]:
            layer = Rhino.DocObjects.Layer()
            layer.Name = name
            layer.Color = System.Drawing.Color.Black
            idx[name] = out.Layers.Add(layer)

        def attr(layer):
            a = Rhino.DocObjects.ObjectAttributes()
            a.LayerIndex = idx[layer]
            return a

        cursor = 0.0
        for v, (right, pb) in zip(views, frames):
            direction, up = v["direction"], v["up"]
            offset = (cursor - pb[0], 0.0)                      # 這個視圖的左緣放在 cursor
            cursor += (pb[2] - pb[0]) + gap
            cam = bb.Center - direction * (bb.Diagonal.Length * 4 + 1000)
            vi = Rhino.DocObjects.ViewportInfo()
            vi.ChangeToParallelProjection(True)
            vi.SetCameraLocation(cam)
            vi.SetCameraDirection(direction)
            vi.SetCameraUp(up)
            half = bb.Diagonal.Length * 2 + 1000
            vi.SetFrustum(-half, half, -half, half, 1, bb.Diagonal.Length * 8 + 2000)
            p = G.HiddenLineDrawingParameters()
            p.SetViewport(vi)
            p.AbsoluteTolerance = tol
            hidden_layers = set(v.get("hidden") or [])
            p.IncludeHiddenCurves = bool(hidden_layers)
            p.IncludeTangentEdges = True
            p.IncludeTangentSeams = False
            p.Flatten = True
            cut = v.get("cut")
            if cut is not None:
                p.AddClippingPlane(G.Plane(cut[0], cut[1]))
            mat = {}
            for i, (g, layer, _) in enumerate(solids):
                p.AddGeometry(g, G.Transform.Identity, str(i))
                mat[str(i)] = layer
            hld = G.HiddenLineDrawing.Compute(p, True)
            camv = G.Vector3d(cam)
            to_sheet = G.Transform.Translation(camv * right + offset[0], camv * up + offset[1], 0)
            n, lines, vbb = {}, 0, G.BoundingBox.Empty
            for seg in hld.Segments:
                if seg.ParentCurve is None or seg.CurveGeometry is None:
                    continue
                st = seg.ParentCurve.SilhouetteType
                if int(st) == 0:
                    continue
                m = mat.get(seg.ParentCurve.SourceObject.Tag)
                if seg.SegmentVisibility == VIS.Visible:
                    layer = m + "-CUT" if st == G.SilhouetteType.SectionCut else m
                elif seg.SegmentVisibility == VIS.Hidden and m in hidden_layers:
                    layer = "S-HIDN"
                else:
                    continue
                c = seg.CurveGeometry.DuplicateCurve()
                c.Transform(to_sheet)
                if c.IsLinear(tol):                              # 直線寫成 LINE，不然 DWG 裡是 SPLINE
                    c = G.LineCurve(c.PointAtStart, c.PointAtEnd)
                    lines += 1
                out.Objects.AddCurve(c, attr(layer))
                vbb.Union(c.GetBoundingBox(True))
                n[layer] = n.get(layer, 0) + 1
            info = {"offset": [round(offset[0], 6), round(offset[1], 6)], "written": n, "written_total": sum(n.values()),
                    "as_line": lines, "bbox": [round(x, 3) for x in (vbb.Min.X, vbb.Min.Y, vbb.Max.X, vbb.Max.Y)],
                    "right": [right.X, right.Y, right.Z], "up": [up.X, up.Y, up.Z]}
            if cut is not None and hatch:
                plane = G.Plane(cut[0], cut[1])
                flat = G.Transform.ChangeBasis(G.Plane.WorldXY, G.Plane(G.Point3d.Origin, right, up))
                move = G.Transform.Translation(offset[0], offset[1], 0)
                count, cut_parts = 0, []
                for g, layer, pname in solids:
                    ok, curves, _ = G.Intersect.Intersection.BrepPlane(g, plane, tol)
                    if not ok or not curves or len(curves) == 0:
                        continue
                    cut_parts.append(pname)
                    spec = hatch.get(layer)
                    if not spec:
                        continue
                    pat = spec["pattern"]
                    scale = spec["scale"] if "scale" in spec else hatch_scale(pat, spec["spacing"])
                    pi = out.HatchPatterns.Find(pat, True)
                    if pi < 0:
                        pi = out.HatchPatterns.Add(getattr(Rhino.DocObjects.HatchPattern.Defaults, pat))
                    for c in G.Curve.JoinCurves(curves, tol):
                        if not c.IsClosed:
                            continue
                        c.Transform(flat)
                        flatten = G.Transform.PlanarProjection(G.Plane.WorldXY)
                        c.Transform(flatten)
                        c.Transform(move)
                        for hz in G.Hatch.Create(c, pi, math.radians(spec.get("angle", 0.0)), scale, tol):
                            out.Objects.AddHatch(hz, attr("A-HATCH"))
                            count += 1
                info["hatches"] = count
                info["cut_parts"] = cut_parts
            report["views"][v["name"]] = info
        o = Rhino.FileIO.FileWriteOptions()
        o.SuppressDialogBoxes = True
        if not out.WriteFile(target, o):
            raise RuntimeError("DWG 存檔失敗：" + target)
    finally:
        out.Dispose()
    report["target"] = os.path.relpath(target, ws_root()).replace("\\", "/")
    report["target_sha256"] = sha256(target)
    report["rhino"] = str(Rhino.RhinoApp.Version)
    if report_path:
        folder = os.path.dirname(report_path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        System.IO.File.WriteAllText(report_path, json.dumps(report, ensure_ascii=False, indent=1), System.Text.UTF8Encoding(False))
    return report


def capture(doc, path, camera, target, bbox=None, width=1000, height=700, mode="Shaded"):
    """把目前文件的作用中視圖存成 PNG（之後用讀檔工具看圖）。會改視圖的鏡頭，不改模型。"""
    path = safe_target(path)
    view = doc.Views.ActiveView
    if view is None:
        raise RuntimeError("這個文件沒有視圖（headless 文件不能截圖）")
    vp = view.ActiveViewport
    vp.ChangeToPerspectiveProjection(True, 50.0)
    vp.SetCameraLocations(target, camera)
    dm = Rhino.Display.DisplayModeDescription.FindByName(mode)
    if dm is not None:
        vp.DisplayMode = dm
    if bbox is not None:
        vp.ZoomBoundingBox(bbox)
    vc = Rhino.Display.ViewCapture()
    vc.Width, vc.Height = int(width), int(height)
    vc.DrawGrid = False
    vc.DrawAxes = False
    vc.DrawGridAxes = False
    bmp = vc.CaptureToBitmap(view)
    if bmp is None:
        raise RuntimeError("截圖失敗")
    bmp.Save(path, System.Drawing.Imaging.ImageFormat.Png)
    return {"path": os.path.relpath(path, ws_root()).replace("\\", "/"), "width": int(width), "height": int(height)}
