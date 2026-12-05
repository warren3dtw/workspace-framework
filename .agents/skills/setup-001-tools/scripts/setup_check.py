"""這台電腦能不能用這套工作架構：一次偵測所有工具的安裝和註冊（只用 Python 標準庫；只偵測，不安裝、不改設定）。

用法（在 repo 根目錄）：
  py skills/setup-001-tools/scripts/setup_check.py [--need base|drawing|ifc|all] [--root .] [--json 輸出.json]

  --need base     Rhino、Rhino MCP 的註冊、CADCraft CLI、專案權限、技能副本（每個人都要）
  --need drawing  base ＋ 出圖要的 Python 套件（PyMuPDF、Pillow）
  --need ifc      base ＋ IFC 要的 Python 套件（IfcOpenShell、numpy；openpyxl 選用）
  --need all      全部（預設）

退出碼：0 必要項目都有；2 有必要項目缺少（照每一項的「怎麼補」做，安裝和改設定前先問使用者）；1 偵測程式出錯。
偵測不到的事：Rhino 授權、MCP 工具有沒有注入到目前的工作階段（由 agent 看工具清單）。
"""
import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ifc_env  # noqa: E402  同資料夾：Rhino 登錄檔偵測、IfcOpenShell 試跑

REQUIRED_ALLOW = ["mcp__rhino", "Bash(*cadcraft-cli* *)", "PowerShell(*cadcraft-cli* *)"]

# 名稱 → (哪些 --need 會用到, 必要 required／選用 optional, 用途, 怎麼補)
ITEMS = [
    ("python", ("base",), "required", "執行 ws.py 和所有腳本", "安裝 Python 3.9 以上（python.org 的安裝程式，勾選 py 啟動器）"),
    ("git", ("base",), "required", "取得和更新工作架構", "安裝 Git for Windows"),
    ("git_identity", ("base",), "optional", "commit 時的作者", "git config --global user.name \"<名字>\"；git config --global user.email \"<信箱>\""),
    ("claude_cli", ("base",), "required", "Claude Code；註冊 MCP 要用它的 claude mcp 指令", "安裝 Claude Code（照官方安裝說明）"),
    ("codex_cli", ("base",), "optional", "Codex（不用就不必裝）", "需要時安裝 Codex CLI"),
    ("rhino", ("base",), "required", "建模、Make2D、讀寫 3dm", "安裝 Rhino 8 並完成授權"),
    ("rhino_mcp_router", ("base",), "required", "Rhino MCP 的執行檔", "在 Rhino 8 的套件管理員（PackageManager）安裝 Rhino MCP Platform，重開 Rhino 一次"),
    ("claude_rhino_mcp", ("base",), "required", "Claude Code 的工作階段才會有 mcp__rhino__* 工具",
     "powershell -ExecutionPolicy Bypass -File skills/setup-001-tools/scripts/configure-tools.ps1 -Mode Apply -ProjectRoot .（然後重開 Claude Code）"),
    ("codex_rhino_mcp", ("base",), "optional", "Codex 的 Rhino MCP（Codex 目前建不了 slot，只做紀錄）", "同上一項的 configure-tools.ps1 -Mode Apply"),
    ("cadcraft_cli", ("base",), "required", "讀寫 DWG、排版、出 PDF", "安裝 CADCraft；不在預設位置時把環境變數 CADCRAFT_CLI 設成 cadcraft-cli.exe 的完整路徑"),
    ("cadcraft_mcp", ("base",), "optional", "要邊畫邊看時才用（SKILL.md「CADCraft 的 MCP」）", "使用者要求時才註冊：claude mcp add --scope user cadcraft -- <cadcraft-cli 完整路徑> mcp"),
    ("project_permissions", ("base",), "required", "Rhino MCP 和 cadcraft-cli 不用每次詢問", "configure-tools.ps1 -Mode Apply 會補上，不動其他設定"),
    ("hooks", ("base",), "required", "攔截已知會出事的操作（docs/harness/HOOKS.md）", "git pull 取回 .claude/settings.json 和 scripts/hooks/agent_guard.py"),
    ("skills_installed", ("base",), "required", ".claude/skills 和 .agents/skills 的副本", "python scripts/ws.py install --all（有 profile 的技能照 ws.py skills 列的 profile 各裝一次）"),
    ("knowledge", ("base",), "optional", "知識庫（選用）", "python scripts/ws.py kb link"),
    ("pymupdf", ("drawing",), "required", "PDF 檢查（pdf_check.py）、合併多頁 PDF", "py -m pip install PyMuPDF"),
    ("pillow", ("drawing",), "required", "量字寬排標籤（cadcraft_sheet.py）", "py -m pip install Pillow"),
    ("ifcopenshell", ("ifc",), "required", "讀寫和驗證 IFC", "py -m pip install <ifc_baseline.json 的 pip_install>"),
    ("numpy", ("ifc",), "required", "IFC 轉 3dm 的座標轉換", "同上"),
    ("openpyxl", ("ifc", "drawing"), "optional", "構件表、清單、數量總表 xlsx", "py -m pip install openpyxl"),
]


def run(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except Exception as e:
        return -1, "", "%s: %s" % (type(e).__name__, e)


def norm(p):
    # 設定檔裡是 Windows 路徑；先把反斜線換掉，在 Linux（CI）上比對才會一致
    return os.path.normcase(os.path.normpath(p.replace("\\", "/"))) if p else ""


def find_router():
    app = os.environ.get("APPDATA", "")
    stable = os.path.join(app, "McNeel", "Rhinoceros", "ai", "bin", "rhino-mcp-router.exe")
    if os.path.isfile(stable):
        return {"ok": True, "path": stable, "note": "穩定入口"}
    base = os.path.join(app, "McNeel", "Rhinoceros", "packages", "8.0", "Rhino-MCP-Platform")
    if os.path.isdir(base):
        for ver in sorted(os.listdir(base), reverse=True):
            cand = os.path.join(base, ver, "router", "win-x64", "rhino-mcp-router.exe")
            if os.path.isfile(cand):
                return {"ok": True, "path": cand, "note": "套件資料夾 %s（沒有穩定入口）" % ver}
    return {"ok": False, "error": "找不到 rhino-mcp-router.exe"}


def claude_config():
    p = os.path.join(os.path.expanduser("~"), ".claude.json")
    if not os.path.isfile(p):
        return {}
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def claude_mcp(cfg, name, root):
    """回傳 (範圍, 設定)；user 範圍優先，再找這個資料夾的 local 範圍。"""
    s = (cfg.get("mcpServers") or {}).get(name)
    if s:
        return "user", s
    for path, proj in (cfg.get("projects") or {}).items():
        if norm(path) == norm(root):
            s = (proj.get("mcpServers") or {}).get(name)
            if s:
                return "local（只有這個資料夾）", s
    return None, None


def codex_rhino():
    home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
    p = os.path.join(home, "config.toml")
    if not os.path.isfile(p):
        return None
    text = open(p, encoding="utf-8", errors="replace").read()
    m = re.search(r"(?ms)^\[mcp_servers\.rhino\]\s*\n(.*?)(?=^\[|\Z)", text)
    if not m:
        return None
    c = re.search(r"(?m)^command\s*=\s*['\"]([^'\"]+)['\"]", m.group(1))
    return c.group(1).replace("\\\\", "\\") if c else None


def find_cadcraft():
    cands = [os.environ.get("CADCRAFT_CLI"),
             os.path.join(os.environ.get("ProgramFiles", ""), "ArtCraft", "CADCraft", "cadcraft-cli.exe"),
             shutil.which("cadcraft-cli")]
    for c in cands:
        if c and os.path.isfile(c):
            code, out, err = run([c, "--version"])
            m = re.search(r"cadcraft-cli\s+(\S+)", out)
            return {"ok": code == 0, "path": c, "version": m.group(1) if m else out}
    return {"ok": False, "error": "找不到 cadcraft-cli（環境變數 CADCRAFT_CLI、預設安裝位置、PATH 都沒有）"}


def module(name, attr="__version__"):
    try:
        m = importlib.import_module(name)
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
    return {"ok": True, "version": str(getattr(m, attr, "") or getattr(m, "version", ""))}


def detect(root):
    res = {}
    res["python"] = ifc_env.check_python()
    git = shutil.which("git")
    res["git"] = {"ok": bool(git), "path": git or ""}
    name = run(["git", "config", "user.name"])[1] if git else ""
    mail = run(["git", "config", "user.email"])[1] if git else ""
    res["git_identity"] = {"ok": bool(name and mail), "value": "已設定" if name and mail else "user.name 或 user.email 沒有設定"}
    for key, exe in (("claude_cli", "claude"), ("codex_cli", "codex")):
        p = shutil.which(exe)
        res[key] = {"ok": bool(p), "path": p or ""}
    res["rhino"] = ifc_env.check_rhino()
    router = find_router()
    res["rhino_mcp_router"] = router
    cfg = claude_config()
    scope, s = claude_mcp(cfg, "rhino", root)
    same = bool(s) and router.get("ok") and norm(s.get("command")) == norm(router["path"])
    res["claude_rhino_mcp"] = {"ok": bool(same), "scope": scope or "", "command": (s or {}).get("command", ""),
                               "error": "" if same else ("沒有註冊" if not s else "註冊的路徑和找到的 router 不同")}
    cx = codex_rhino()
    res["codex_rhino_mcp"] = {"ok": bool(cx) and router.get("ok") and norm(cx) == norm(router["path"]), "command": cx or ""}
    cad = find_cadcraft()
    bl = os.path.join(root, "docs", "harness", "cadcraft-baseline.json")
    if cad.get("ok") and os.path.isfile(bl):
        base = json.load(open(bl, encoding="utf-8")).get("version", "")
        cad["baseline"] = base
        cad["vs_baseline"] = ifc_env.compare(cad.get("version"), base)
    res["cadcraft_cli"] = cad
    scope, s = claude_mcp(cfg, "cadcraft", root)
    res["cadcraft_mcp"] = {"ok": bool(s), "scope": scope or "", "args": (s or {}).get("args", []),
                           "note": "args 有 --connect 時連的是使用者開著的 CADCraft 視窗" if s else ""}
    sp = os.path.join(root, ".claude", "settings.json")
    try:
        st = json.load(open(sp, encoding="utf-8"))
    except Exception:
        st = {}
    allow = (st.get("permissions") or {}).get("allow") or []
    miss = [a for a in REQUIRED_ALLOW if a not in allow]
    res["project_permissions"] = {"ok": not miss, "missing": miss}
    res["hooks"] = {"ok": bool((st.get("hooks") or {}).get("PreToolUse")) and os.path.isfile(os.path.join(root, "scripts", "hooks", "agent_guard.py")),
                    "py_launcher": bool(shutil.which("py") or shutil.which("python3"))}
    masters = sorted(d for d in os.listdir(os.path.join(root, "skills"))
                     if not d.startswith("_") and os.path.isfile(os.path.join(root, "skills", d, "SKILL.md")))
    lack = [d for d in masters for base in (".claude", ".agents")
            if not os.path.isfile(os.path.join(root, base, "skills", d, "SKILL.md"))]
    res["skills_installed"] = {"ok": not lack, "masters": len(masters), "missing_copies": sorted(set(lack))}
    try:
        ws = json.load(open(os.path.join(root, "workspace.json"), encoding="utf-8"))
        kp = (ws.get("knowledge") or {}).get("path", "")
        res["knowledge"] = {"ok": bool(kp) and os.path.isdir(os.path.join(root, kp)), "path": kp}
    except Exception as e:
        res["knowledge"] = {"ok": False, "error": str(e)}
    res["pymupdf"] = module("pymupdf", "VersionBind")
    if not res["pymupdf"]["ok"]:
        res["pymupdf"] = module("fitz", "VersionBind")      # 舊版的模組名稱
    res["pillow"] = module("PIL")
    for m in ("ifcopenshell", "numpy", "openpyxl"):
        res[m] = ifc_env.check_module(m)
    if res["ifcopenshell"]["ok"]:
        sm = ifc_env.smoke_ifcopenshell()
        res["ifcopenshell"]["smoke"] = sm
        if not sm["ok"]:
            res["ifcopenshell"].update(ok=False, error="裝了但試跑失敗：%s" % sm.get("error", sm))
    return res


def decide(results, need):
    """回傳 (退出碼, 缺少的必要項目, 缺少的選用項目)。need：base、drawing、ifc、all。"""
    groups = {"base": {"base"}, "drawing": {"base", "drawing"}, "ifc": {"base", "ifc"}, "all": {"base", "drawing", "ifc"}}[need]
    miss_req, miss_opt = [], []
    for name, needs, level, _use, _fix in ITEMS:
        if not groups.intersection(needs) or results.get(name, {}).get("ok"):
            continue
        (miss_req if level == "required" else miss_opt).append(name)
    return (2 if miss_req else 0), miss_req, miss_opt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--need", choices=["base", "drawing", "ifc", "all"], default="all")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if not os.path.isfile(os.path.join(root, "workspace.json")):
        print("這裡不是工作架構的根目錄（沒有 workspace.json）：%s" % root, file=sys.stderr)
        return 1
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    res = detect(root)
    code, miss_req, miss_opt = decide(res, a.need)
    info = {n: (needs, level, use, fix) for n, needs, level, use, fix in ITEMS}
    for name, needs, level, use, fix in ITEMS:
        r = res.get(name, {})
        state = "有" if r.get("ok") else ("缺" if name in miss_req else ("選用，沒有" if name in miss_opt else "這次不需要"))
        detail = (r.get("version") or r.get("path") or r.get("command") or r.get("value") or r.get("error")
                  or "、".join(r.get("missing_copies") or r.get("missing") or []) or "")
        if r.get("vs_baseline") not in (None, "same"):
            detail += "（基準 %s，%s）" % (r.get("baseline"), r.get("vs_baseline"))
        print("[%s] %s：%s" % (state, name, detail))
    if miss_req or miss_opt:
        print("\n要補的（安裝和改設定前先問使用者，一次一項，補完重跑偵測）：")
        for name in miss_req + miss_opt:
            print("- %s%s：%s\n  怎麼補：%s" % (name, "" if name in miss_req else "（選用）", info[name][2], info[name][3]))
    print("\n偵測不到、要另外確認的：Rhino 授權；目前的工作階段有沒有 mcp__rhino__* 工具（改完註冊要重開工作階段）。")
    print("下一步：" + ("必要項目都有，可以開始工作" if code == 0 else "先補必要項目：" + "、".join(miss_req)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fo:
            json.dump({"need": a.need, "exit": code, "missing_required": miss_req, "missing_optional": miss_opt,
                       "checks": res}, fo, ensure_ascii=False, indent=1)
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print("偵測程式出錯：%s: %s" % (type(e).__name__, e), file=sys.stderr)
        sys.exit(1)
