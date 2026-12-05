# 需要外部軟體
"""Rhino 任務腳本的骨架：一件工作寫成一支腳本、一次 run_python 送出，最後印一段 JSON 結果。

複製到 work/<專案>/working/<日期_內容>/script/ 再改。照這個骨架寫可以避開已知的問題：
- 只用 Rhino SDK（RhinoCommon），不下 Rhino 指令，不用 rhinoscriptsyntax 的 Command。
- 讀別的檔案用 RhinoDoc.OpenHeadless：不換掉 slot 目前的文件（RhinoDoc.Open 會讓 router 失去 slot）。
- 列舉物件一律含隱藏和鎖定；刪除用 delete_all()，鎖定、關閉圖層上的也刪得掉。
- 會改 slot 文件的腳本，開頭先 check_slot()：文件不是自己的就停。
- 大量新增或修改時先關重繪，結束一定打開。
- 寫檔前檢查：不寫進 raw/，不覆寫已存在的檔案。
- 結果用 print(json.dumps(...)) 回傳；數量、尺寸、SHA256 都放進去，當驗收證據。
"""
import hashlib
import json
import os
import traceback

import Rhino


def ws_root():
    """repo 根目錄（有 workspace.json 的資料夾）。Rhino 裡沒有 __file__，先設環境變數 WS_ROOT。"""
    for start in (os.environ.get("WS_ROOT"), globals().get("__file__"), os.getcwd()):
        d = os.path.abspath(start) if start else None
        while d:
            if os.path.isfile(os.path.join(d, "workspace.json")):
                return d
            d = None if os.path.dirname(d) == d else os.path.dirname(d)
    raise RuntimeError("找不到 repo 根目錄：設環境變數 WS_ROOT")


def ws(rel):
    return os.path.normpath(os.path.join(ws_root(), rel))


def all_objects(d):
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = True
    s.LockedObjects = True
    return list(d.Objects.GetObjectList(s))


def delete_all(d, objs):
    """刪除物件，不管它是不是隱藏、鎖定，或在鎖定、關閉的圖層上。回傳刪不掉的件數。"""
    return sum(0 if d.Objects.Delete(o, True, True) else 1 for o in objs)


def check_slot(project):
    """會改 slot 文件的腳本開頭呼叫：標記（rhino_slot.py 的 claim／load 寫的）不是這個專案的就停。"""
    d = globals().get("__rhino_doc__")
    if d is None:
        raise RuntimeError("沒有 __rhino_doc__：要在 Rhino MCP 的 run_python 裡執行")
    owner = d.Strings.GetValue("ws_slot", "project")
    if owner != project:
        raise RuntimeError("這個 slot 的文件不是自己的：標記 %s，文件「%s」，%d 件。停止，問使用者是不是在這個視窗開了別的檔。"
                           % (owner or "沒有", d.Name or "未命名", len(all_objects(d))))
    return d


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def safe_target(path):
    """寫檔前的檢查：不寫進 raw/，不覆寫已存在的檔案（換新的版本號）。"""
    norm = path.replace("\\", "/").lower()
    if "/raw/" in norm:
        raise RuntimeError("不寫進 raw/：" + path)
    if os.path.exists(path):
        raise RuntimeError("檔案已存在，用新的版本號：" + path)
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    return path


# ---- 這次工作的參數（改這裡；尺寸、公差、圖層名稱讀專案的 PROJECT，不填常見值）
SOURCE = "work/<專案>/raw/3dm/<來源>.3dm"                      # 唯讀
TARGET = "work/<專案>/working/<日期_內容>/3dm/<名稱>_v01.3dm"   # 新檔


def main():
    result = {"source": SOURCE, "target": TARGET}
    # 要改 slot 目前的文件（使用者看得到的那個視窗）時，先核對：doc = check_slot("<專案代號>")
    # 下面的範例只用 OpenHeadless 處理別的檔案，不碰 slot 的文件，所以不用核對。
    src = Rhino.RhinoDoc.OpenHeadless(ws(SOURCE))
    if src is None:
        raise RuntimeError("打不開 " + SOURCE)
    try:
        result["units"] = str(src.ModelUnitSystem)
        result["objects_before"] = len(all_objects(src))
        src.Views.RedrawEnabled = False
        # ---- 在這裡用 RhinoCommon 做這次的工作（對 src 操作）----
        result["objects_after"] = len(all_objects(src))
        out = safe_target(ws(TARGET))
        if not src.WriteFile(out, Rhino.FileIO.FileWriteOptions()):
            raise RuntimeError("存檔失敗：" + out)
        result["sha256"] = sha256(out)
        back = Rhino.RhinoDoc.OpenHeadless(out)             # 讀回檔案核對，不只看腳本當下的結果
        try:
            result["objects_read_back"] = len(all_objects(back))
        finally:
            back.Dispose()
        if result["objects_read_back"] != result["objects_after"]:
            raise RuntimeError("讀回的件數和存檔前不同")
    finally:
        src.Views.RedrawEnabled = True
        src.Dispose()
    return result


try:
    print(json.dumps({"ok": True, "result": main()}, ensure_ascii=False))
except Exception as e:                      # 把錯誤當結果回傳，不讓呼叫看起來像空回傳
    print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e),
                      "traceback": traceback.format_exc()[-2000:]}, ensure_ascii=False))
