#!/usr/bin/env python3
"""新建專案：建立並登記。只用 Python 標準庫。

用法：python skills/ops-007-new-project/scripts/new_project.py <代號> --title "標題" [--file <路徑> ...] [--dry-run] [--mode <模式>]

  <代號>      英文小寫、數字、連字號，例如 riverside-park
  --title     標題（中文案名）；看板和 ws.py status 會顯示
  --mode      平常不用給：專案不分模式，預設登記全部（drawing,animation）。只有使用者指定時才給
  --file      使用者給的輸入檔，複製進 work/<代號>/raw/<類型>/（可以重複；原檔不動）
  --dry-run   只檢查並印出會做什麼，不建立任何東西

做的事：
  1. 檢查代號、模式、有沒有同名（不分大小寫）的專案或資料夾、要複製的檔案在不在
  2. python scripts/ws.py new project：登記 workspace.json，建 docs/projects/<代號>/ 和 work/<代號>/ 三層
  3. 在根目錄 .gitignore 加這個專案的一段（案件資料只進腳本、JSON、CSV）
  4. 有 --file 就用 python scripts/ws.py file 複製進 raw/
  5. 讀回確認並印出結果

退出碼：0 完成；2 檢查沒過（沒有建立任何東西）；1 建到一半出錯（訊息會寫做到哪一步）。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ID_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SECTION_MARK = "# 新專案照下面這一段複製"


def find_root():
    here = Path(__file__).resolve()
    for folder in here.parents:
        if (folder / "workspace.json").is_file():
            return folder
    sys.exit("找不到 workspace.json：這支腳本要在工作架構的 repo 裡執行")


def problems(pid, modes, cfg, existing_names, files=()):
    """回傳檢查沒過的原因（空的表示可以建）。existing_names 是 work/ 和 docs/projects/ 底下現有的資料夾名稱。"""
    out = []
    if not ID_RE.fullmatch(pid):
        out.append(f"代號「{pid}」只能用英文小寫、數字和連字號（例如 riverside-park）；中文名放 --title")
    known = [p["id"] for p in cfg.get("projects", [])]
    if pid in known:
        out.append(f"專案 {pid} 已經登記過了")
    clash = sorted({n for n in existing_names if n.lower() == pid.lower()})
    if clash and pid not in known:
        out.append(f"已經有同名的資料夾（{'、'.join(clash)}）：這是之前只建資料夾、沒登記的專案，"
                   "要登記它請照 DEVELOPMENT「僅工作資料夾專案什麼時候要登記」，不是新建")
    bad = [m for m in modes if m not in cfg.get("modes", {})]
    if bad or not modes:
        out.append(f"模式 {'、'.join(bad) or '（沒給）'} 不存在；可以用：{'、'.join(cfg.get('modes', {}))}")
    for f in files:
        if not Path(f).is_file():
            out.append(f"檔案不存在或是資料夾：{f}")
    return out


def all_modes(cfg):
    """專案不分模式：全部的模式（general 沒有自己的規則，不用列）。"""
    return [m for m in cfg.get("modes", {}) if m != "general"] or ["general"]


def gitignore_block(pid, title):
    label = f"# {pid}" + (f"（{title}）" if title and title != pid else "")
    return [label, f"work/{pid}/**", f"!work/{pid}/**/", f"!work/{pid}/**/*.py",
            f"!work/{pid}/**/*.json", f"!work/{pid}/**/*.csv", f"!work/{pid}/**/.gitkeep"]


def add_gitignore(text, pid, title=""):
    """把專案的一段加進 .gitignore 的文字。回傳 (新文字, 有沒有改)。已經有就不動。"""
    lines = text.splitlines()
    if f"work/{pid}/**" in lines:
        return text, False
    block = gitignore_block(pid, title)
    at = next((i + 1 for i, l in enumerate(lines) if l.startswith(SECTION_MARK)), None)
    if at is None:
        lines = lines + block
    else:
        lines[at:at] = block
    return "\n".join(lines) + "\n", True


def run(root, *args):
    r = subprocess.run([sys.executable, str(root / "scripts" / "ws.py"), *args], cwd=root,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def take(args, name, many=False):
    values = []
    while name in args:
        i = args.index(name)
        if i + 1 >= len(args):
            sys.exit(f"{name} 後面要接值")
        values.append(args[i + 1])
        del args[i:i + 2]
    if many:
        return values
    return values[-1] if values else None


def main(argv):
    args = list(argv)
    dry = "--dry-run" in args
    if dry:
        args.remove("--dry-run")
    title, mode, files = take(args, "--title"), take(args, "--mode"), take(args, "--file", many=True)
    if len(args) != 1 or not title:
        sys.exit(__doc__)
    pid = args[0]
    root = find_root()
    cfg = json.loads((root / "workspace.json").read_text(encoding="utf-8"))
    modes = [m for m in mode.split(",") if m] if mode else all_modes(cfg)
    existing = [p.name for base in (root / "work", root / "docs" / "projects") if base.is_dir()
                for p in base.iterdir() if p.is_dir()]
    bad = problems(pid, modes, cfg, existing, files)
    if bad:
        print("檢查沒過，沒有建立任何東西：")
        for line in bad:
            print(f"  - {line}")
        sys.exit(2)
    plan = [f"登記 workspace.json：{pid}｜{title}｜模式 {'、'.join(modes)}",
            f"建立 docs/projects/{pid}/（README、PROJECT、OPEN、LOG、plans/）",
            f"建立 work/{pid}/raw/、working/、output/",
            f".gitignore 加 work/{pid}/ 的一段（只進 .py、.json、.csv）"]
    plan += [f"複製進 work/{pid}/raw/：{Path(f).name}" for f in files]
    if dry:
        print("會做這些事（--dry-run，沒有建立任何東西）：")
        for line in plan:
            print(f"  - {line}")
        return
    code, out = run(root, "new", "project", pid, "--mode", ",".join(modes), "--title", title)
    print(out)
    if code:
        sys.exit(1)
    gi = root / ".gitignore"
    text = gi.read_text(encoding="utf-8") if gi.is_file() else ""
    new, changed = add_gitignore(text, pid, title)
    if changed:
        with open(gi, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
    print(f".gitignore：{'已加' if changed else '原本就有'} work/{pid}/ 的一段")
    if files:
        code, out = run(root, "file", pid, *files)
        print(out)
        if code:
            print("專案已經建立並登記，但檔案沒有全部複製進 raw/；看上面的訊息，處理後再跑一次 ws.py file。")
            sys.exit(1)
    cfg = json.loads((root / "workspace.json").read_text(encoding="utf-8"))
    ok = (any(p["id"] == pid for p in cfg["projects"])
          and all((root / "docs" / "projects" / pid / n).is_file() for n in ("README.md", "PROJECT.md", "OPEN.md", "LOG.md"))
          and all((root / "work" / pid / d).is_dir() for d in ("raw", "working", "output")))
    if not ok:
        print("讀回確認沒過：workspace.json、docs/projects 或 work 三層有缺，請檢查。")
        sys.exit(1)
    print(f"完成：專案 {pid} 已建立並登記，看板的專案選單現在有它。")
    print(f"接下來：填 docs/projects/{pid}/PROJECT.md 的待確認項目；跑 python scripts/ws.py check。")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
