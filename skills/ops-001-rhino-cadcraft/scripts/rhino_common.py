# 需要外部軟體
"""Rhino 腳本共用的函式。新寫的腳本從這裡取，不要每支腳本各寫一份。

在腳本裡：

    import os, sys
    sys.path.insert(0, os.path.join(WS_ROOT, "skills", "ops-001-rhino-cadcraft", "scripts"))
    import rhino_common as rc

    def main(doc):
        rc.check_slot(doc, "<專案代號>", "main")       # 會改 slot 的文件時
        objs = rc.all_objects(doc)                       # 含隱藏、鎖定，以及關閉、鎖定圖層上的
        ...
        return {"objects": len(objs)}

    rc.emit(main, __rhino_doc__)                         # 印一列 JSON；出錯時印 traceback

（用 rhino_run.py 送出時，WS_ROOT 和 __rhino_doc__ 已經在腳本的全域變數裡，標記也核對過了。）
"""
import hashlib
import json
import os
import traceback

import Rhino

from rhino_slot import all_objects, by_type, delete_all, layer_count, layer_paths, read_mark, ws_root  # noqa: F401
from rhino_slot import check as check_slot  # noqa: F401
from rhino_slot import save as save_copy  # noqa: F401    另存新版本並讀回核對


def ws(rel):
    """相對於 repo 根目錄的路徑 → 完整路徑。"""
    return os.path.normpath(os.path.join(ws_root(), rel))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def safe_target(path):
    """寫檔前的檢查：不寫進 raw/，不覆寫已存在的檔案。"""
    if "/raw/" in path.replace("\\", "/").lower():
        raise RuntimeError("不寫進 raw/：" + path)
    if os.path.exists(path):
        raise RuntimeError("檔案已存在，用新的版本號：" + path)
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    return path


def to_brep(geom):
    """Brep 原樣回傳，Extrusion 轉成 Brep，其他回傳 None。"""
    if isinstance(geom, Rhino.Geometry.Brep):
        return geom
    if isinstance(geom, Rhino.Geometry.Extrusion):
        return geom.ToBrep()
    return None


def layer_path(doc, obj):
    return doc.Layers[obj.Attributes.LayerIndex].FullPath


def by_layer(doc, objs):
    out = {}
    for o in objs:
        out.setdefault(layer_path(doc, o), []).append(o)
    return out


def emit(main, *args):
    """執行 main(*args)，把回傳值印成一列 JSON；出錯時印 {"ok": false, "error", "traceback"}，不讓呼叫看起來像空回傳。"""
    try:
        print(json.dumps({"ok": True, "result": main(*args)}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e),
                          "traceback": traceback.format_exc()[-2500:]}, ensure_ascii=False))
