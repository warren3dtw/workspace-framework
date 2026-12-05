# 需要外部軟體
"""預覽作業的通用指令（經 ops-001 的 rhino_run.py 送出，參數用 vars）。

ACTION：
  status   列出各主題的預覽物件（唯讀）
  show     只顯示 IDS（預覽物件＋相關原物件），選取 SELECT（預設＝主題的預覽物件），縮放到選取
  clear    刪掉 TOPIC 的預覽物件
  restore  照 STATE 恢復顯示和選取
  capture  存視窗截圖到 PNG（絕對路徑或相對 repo 根目錄）

變數：TOPIC、IDS、SELECT、STATE（相對 repo 根目錄）、PNG。
"""
import os
import sys

sys.path.insert(0, os.path.join(WS_ROOT, "skills", "ops-001-rhino-cadcraft", "scripts"))
sys.path.insert(0, os.path.join(WS_ROOT, "skills", "ops-002-preview-edit", "scripts"))
import rhino_common as rc  # noqa: E402
import preview_lib as pv  # noqa: E402
import importlib  # noqa: E402
importlib.reload(pv)                     # slot 的 Python 會快取模組：改過 preview_lib 後要重新載入

ACTION = globals().get("ACTION", "status")
TOPIC = globals().get("TOPIC", "")
IDS = list(globals().get("IDS", []))
SELECT = globals().get("SELECT")
STATE = globals().get("STATE", "")
PNG = globals().get("PNG", "")


def main(doc):
    if ACTION == "status":
        out = {}
        for o in rc.all_objects(doc):
            p = rc.layer_path(doc, o)
            if p.startswith(pv.ROOT + "::"):
                out.setdefault(p, []).append(o.Attributes.Name)
        return out
    if not TOPIC and ACTION in ("show", "clear"):
        raise RuntimeError("沒有給 TOPIC")
    if ACTION == "show":
        prev = [str(o.Id) for o in pv.preview_objects(doc, TOPIC)]
        if STATE:
            pv.save_display(doc, STATE)          # 已經有紀錄時沿用（不覆寫）
        off = pv.show_only(doc, prev + IDS)
        sel = SELECT if SELECT is not None else prev
        pv.select(doc, sel)
        pv.zoom(doc, sel or prev + IDS)
        return {"preview": len(prev), "related": len(IDS), "selected": len(sel), "on_off_layers": off}
    if ACTION == "clear":
        return {"deleted": pv.clear(doc, TOPIC)}
    if ACTION == "restore":
        return {"changed": pv.restore_display(doc, STATE)}
    if ACTION == "capture":
        path = PNG if os.path.isabs(PNG) else rc.ws(PNG)
        return {"png": pv.capture(doc, path)}
    raise RuntimeError("不認得的 ACTION：" + ACTION)


rc.emit(main, __rhino_doc__)
