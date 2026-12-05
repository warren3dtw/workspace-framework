"""IFC 工具環境偵測（只用 Python 標準庫；偵測不安裝任何東西）。

用法：py -I ifc_env.py --need export|import|all [--json 輸出.json]
  --need export  3dm → IFC
  --need import  IFC → 3dm
退出碼：0 必要項目都有，可以繼續執行技能；2 有必要項目缺少，走 SKILL.md 的「安裝流程」；
       1 偵測程式本身出錯。
版本和基準（ifc_baseline.json）不同只提醒，不擋；結果要重新查證。
Rhino MCP 工具有沒有注入，Python 看不到，由 agent 自己核對工具 schema。
"""
import argparse
import importlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

# 每項：誰需要（export／import）、必要或選用、用途
ITEMS = {
    "python": {"need": {"export": "required", "import": "required"},
               "use": "寫 IFC、讀回檢查（標準庫）；跑 IfcOpenShell"},
    "ifcopenshell": {"need": {"export": "required", "import": "required"},
                     "use": "export：格式與規則驗證、逐件建幾何；import：讀 IFC、取幾何與屬性"},
    "numpy": {"need": {"export": "optional", "import": "required"},
              "use": "import：座標轉換、參考網格體積"},
    "openpyxl": {"need": {"export": "optional", "import": "optional"},
                 "use": "構件表、清單 xlsx"},
    "rhino": {"need": {"export": "required", "import": "required"},
              "use": "export：讀 3dm 取幾何；import：重建並存 3dm（經 Rhino MCP）"},
    "rhino_ifc_plugin": {"need": {"export": "info", "import": "info"},
                         "use": "Rhino 內建 IFC 外掛；需要 VisualARQ 授權，本技能不依賴它"},
}


def vtuple(v):
    """'0.9.0.post1' → (0, 9, 0)；只比到前三段數字。"""
    out = []
    for part in str(v).replace("-", ".").split("."):
        num = ""
        for ch in part:
            if ch.isdigit():
                num += ch
            else:
                break
        if num == "":
            break
        out.append(int(num))
        if len(out) == 3:
            break
    while len(out) < 3:
        out.append(0)
    return tuple(out)


def compare(found, baseline):
    """回傳 'same'、'newer'、'older' 或 'unknown'（只比前三段）。"""
    if not found or not baseline:
        return "unknown"
    a, b = vtuple(found), vtuple(baseline)
    return "same" if a == b else ("newer" if a > b else "older")


def decide(results, need):
    """依偵測結果決定下一步。results: {名稱: {"ok": bool}}。回傳 (退出碼, 缺少的必要項目, 缺少的選用項目)。"""
    missing_req, missing_opt = [], []
    for name, meta in ITEMS.items():
        roles = ["export", "import"] if need == "all" else [need]
        levels = {meta["need"][r] for r in roles}
        ok = results.get(name, {}).get("ok", False)
        if ok:
            continue
        if "required" in levels:
            missing_req.append(name)
        elif "optional" in levels:
            missing_opt.append(name)
    return (2 if missing_req else 0), missing_req, missing_opt


def check_python():
    v = "%d.%d.%d" % sys.version_info[:3]
    return {"ok": sys.version_info >= (3, 9), "version": v, "path": sys.executable,
            "note": "" if sys.version_info >= (3, 9) else "需要 3.9 以上"}


def check_module(name):
    try:
        m = importlib.import_module(name)
    except Exception as e:  # 缺套件或 DLL 載入失敗都算沒有
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
    v = getattr(m, "version", None) if name == "ifcopenshell" else None
    v = v or getattr(m, "__version__", "")
    return {"ok": True, "version": str(v), "path": os.path.dirname(getattr(m, "__file__", "") or "")}


def smoke_ifcopenshell():
    """建一個 IFC2X3 擠出實體，寫檔、讀回、用 ifcopenshell.geom 算體積，並載入 validate。"""
    try:
        import ifcopenshell
        import ifcopenshell.geom
        import ifcopenshell.validate  # noqa: F401  export 的驗證要用
        f = ifcopenshell.file(schema="IFC2X3")
        o = f.createIfcCartesianPoint((0.0, 0.0, 0.0))
        ax = f.createIfcAxis2Placement3D(o, None, None)
        p2 = f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0)), None)
        prof = f.createIfcRectangleProfileDef("AREA", None, p2, 2.0, 3.0)
        solid = f.createIfcExtrudedAreaSolid(prof, ax, f.createIfcDirection((0.0, 0.0, 1.0)), 4.0)
        tmp = os.path.join(tempfile.mkdtemp(prefix="ifc_env_"), "smoke.ifc")
        f.write(tmp)
        g = ifcopenshell.open(tmp)
        s = ifcopenshell.geom.settings()
        shape = ifcopenshell.geom.create_shape(s, g.by_type("IfcExtrudedAreaSolid")[0])
        verts = shape.verts
        faces = shape.faces
        vol = 0.0
        for i in range(0, len(faces), 3):
            a, b, c = (verts[3 * faces[i + k]:3 * faces[i + k] + 3] for k in range(3))
            vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                    + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
        os.remove(tmp)
        ok = abs(abs(vol) - 24.0) < 1e-6
        return {"ok": ok, "volume": round(abs(vol), 6), "expected": 24.0}
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}


def check_rhino():
    """Windows 登錄檔找 Rhino 8；其他平台只回報找不到。"""
    if os.name != "nt":
        return {"ok": False, "error": "只支援 Windows 的偵測"}
    try:
        import winreg
    except ImportError as e:
        return {"ok": False, "error": str(e)}
    for ver in ("8.0",):
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                k = winreg.OpenKey(hive, r"SOFTWARE\McNeel\Rhinoceros\%s\Install" % ver)
                path = winreg.QueryValueEx(k, "Path")[0]
                try:
                    v = winreg.QueryValueEx(k, "Version")[0]
                except OSError:
                    v = ""
                exe = os.path.join(path, "Rhino.exe")
                return {"ok": os.path.exists(exe), "version": v, "path": path}
            except OSError:
                continue
    return {"ok": False, "error": "登錄檔沒有 Rhino 8"}


def check_rhino_plugin(rhino):
    if not rhino.get("ok"):
        return {"ok": False, "error": "沒有 Rhino"}
    base = os.path.join(os.path.dirname(os.path.normpath(rhino["path"])), "Plug-ins", "IFC")
    files = [n for n in ("IfcImport.rhp", "IfcExport.rhp") if os.path.exists(os.path.join(base, n))]
    return {"ok": bool(files), "files": files,
            "note": "有檔案不代表能載入：沒有 VisualARQ 授權時載入失敗；本技能不用它"}


def pip_ok():
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "--version"], capture_output=True, text=True, timeout=60)
        return r.returncode == 0, (r.stdout or r.stderr).strip()
    except Exception as e:
        return False, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--need", choices=["export", "import", "all"], required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    base = json.load(open(os.path.join(HERE, "ifc_baseline.json"), encoding="utf-8"))["versions"]

    res = {"python": check_python()}
    for m in ("ifcopenshell", "numpy", "openpyxl"):
        res[m] = check_module(m)
    if res["ifcopenshell"]["ok"]:
        sm = smoke_ifcopenshell()
        res["ifcopenshell"]["smoke"] = sm
        if not sm["ok"]:
            res["ifcopenshell"]["ok"] = False
            res["ifcopenshell"]["error"] = "裝了但試跑失敗：%s" % sm.get("error", sm)
    res["rhino"] = check_rhino()
    res["rhino_ifc_plugin"] = check_rhino_plugin(res["rhino"])
    for name, r in res.items():
        if name in base and r.get("version"):
            r["baseline"] = base[name]
            r["vs_baseline"] = compare(r["version"], base[name])

    code, miss_req, miss_opt = decide(res, a.need)
    pok, pver = pip_ok()
    report = {"need": a.need, "result": "continue" if code == 0 else "install",
              "missing_required": miss_req, "missing_optional": miss_opt,
              "pip": {"ok": pok, "version": pver}, "checks": res,
              "reminder": "Rhino MCP 工具（mcp__rhino__*）有沒有注入要由 agent 核對；沒有就停止回報，不自己啟動 router"}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fo:
            fo.write(text)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    for name, r in res.items():
        if r.get("vs_baseline") not in (None, "same"):
            print("提醒：%s %s，基準 %s（%s），結果要重新查證" % (name, r["version"], r["baseline"], r["vs_baseline"]))
    print("下一步：" + ("繼續執行技能" if code == 0 else "走安裝流程，缺少：" + "、".join(miss_req)))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print("偵測程式出錯：%s: %s" % (type(e).__name__, e), file=sys.stderr)
        sys.exit(1)
