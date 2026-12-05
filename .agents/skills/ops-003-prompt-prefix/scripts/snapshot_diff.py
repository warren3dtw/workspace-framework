"""比對兩份 slot 快照，列出差異（只用標準庫，可以在 Rhino 外面測）。

快照的格式（prefix_state.py 的 snap 產生）：
    {"objects": {<物件 ID>: {"type", "layer", "name", "hidden", "locked", "crc", "bb": [6 個數], "vol", "faces", "ut"}},
     "layers": [<圖層完整路徑>...]}
"""

MOVE_TOL = 0.01      # mm：外框差在這以內算沒動
VOL_TOL = 1.0        # mm³


def _size(bb):
    return [bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]]


def _brief(sid, o):
    return {"id": sid, "name": o.get("name") or "", "layer": o.get("layer"), "type": o.get("type")}


def _geometry_change(a, b):
    """幾何變了：分成「移動」（大小和體積不變，只是位置變了）和「改形狀」。"""
    out = {}
    ba, bb = a.get("bb"), b.get("bb")
    va, vb = a.get("vol"), b.get("vol")
    if va is not None and vb is not None:
        out["vol_before_m3"] = round(va / 1e9, 5)
        out["vol_after_m3"] = round(vb / 1e9, 5)
        out["vol_diff_m3"] = round((vb - va) / 1e9, 5)
    elif va is not None or vb is not None:
        out["solid_before"] = va is not None
        out["solid_after"] = vb is not None
    if ba and bb:
        same_size = max(abs(p - q) for p, q in zip(_size(ba), _size(bb))) < MOVE_TOL
        d = [round(bb[i] - ba[i], 2) for i in range(3)]
        d2 = [round(bb[i + 3] - ba[i + 3], 2) for i in range(3)]
        same_vol = va is None or vb is None or abs(va - vb) < VOL_TOL
        moved = max(abs(x) for x in d) >= MOVE_TOL
        if same_size and same_vol and moved and d == d2 and a.get("faces") == b.get("faces"):
            out["kind"] = "移動"
            out["move"] = d
            return out
        out["size_before"] = [round(x, 1) for x in _size(ba)]
        out["size_after"] = [round(x, 1) for x in _size(bb)]
        if not same_size or moved:
            out["bbox_min_shift"] = d
            out["bbox_max_shift"] = d2
    if a.get("faces") != b.get("faces"):
        out["faces"] = [a.get("faces"), b.get("faces")]
    out["kind"] = "改形狀"
    return out


def diff(before, after):
    A, B = before.get("objects", {}), after.get("objects", {})
    res = {"added": [], "deleted": [], "geometry": [], "layer": [], "name": [], "usertext": [],
           "hidden": [], "shown": [], "locked": [], "unlocked": []}
    for sid in sorted(set(B) - set(A)):
        r = _brief(sid, B[sid])
        if B[sid].get("vol") is not None:
            r["vol_m3"] = round(B[sid]["vol"] / 1e9, 5)
        if B[sid].get("bb"):
            r["size"] = [round(x, 1) for x in _size(B[sid]["bb"])]
        res["added"].append(r)
    for sid in sorted(set(A) - set(B)):
        r = _brief(sid, A[sid])
        if A[sid].get("vol") is not None:
            r["vol_m3"] = round(A[sid]["vol"] / 1e9, 5)
        res["deleted"].append(r)
    for sid in sorted(set(A) & set(B)):
        a, b = A[sid], B[sid]
        if a.get("crc") != b.get("crc") or a.get("type") != b.get("type"):
            r = _brief(sid, b)
            r.update(_geometry_change(a, b))
            res["geometry"].append(r)
        if a.get("layer") != b.get("layer"):
            res["layer"].append({"id": sid, "name": b.get("name") or "", "before": a.get("layer"), "after": b.get("layer")})
        if (a.get("name") or "") != (b.get("name") or ""):
            res["name"].append({"id": sid, "layer": b.get("layer"), "before": a.get("name") or "", "after": b.get("name") or ""})
        if a.get("ut") != b.get("ut"):
            res["usertext"].append(_brief(sid, b))
        if bool(a.get("hidden")) != bool(b.get("hidden")):
            res["hidden" if b.get("hidden") else "shown"].append(sid)
        if bool(a.get("locked")) != bool(b.get("locked")):
            res["locked" if b.get("locked") else "unlocked"].append(sid)
    la, lb = set(before.get("layers", [])), set(after.get("layers", []))
    res["layers_added"] = sorted(lb - la)
    res["layers_deleted"] = sorted(la - lb)
    res["count_before"] = len(A)
    res["count_after"] = len(B)
    res["summary"] = {k: len(v) for k, v in res.items() if isinstance(v, list)}
    res["model_changed"] = any(res["summary"][k] for k in ("added", "deleted", "geometry", "layer", "name", "usertext",
                                                           "layers_added", "layers_deleted"))
    return res
