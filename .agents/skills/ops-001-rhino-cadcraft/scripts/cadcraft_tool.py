#!/usr/bin/env python3
"""cadcraft-cli 的共用入口：找執行檔、查指令、一次送出多個指令並檢查錯誤、保護來源與已交付的檔案。

可以當模組用（放在專案腳本的開頭）：

    import sys; sys.path.insert(0, <這個資料夾>)
    import cadcraft_tool as cc
    cc.run(out_dwg, [cc.cmd("layout.set", name="Model"), cc.cmd("line", ...)], save=out_dwg)

也可以當指令用（Windows 把 python 換成 py）：

    python cadcraft_tool.py doctor                 # 執行檔、版本、指令目錄有沒有快取
    python cadcraft_tool.py find plot layout       # 在指令目錄裡找指令，只印符合的幾列
    python cadcraft_tool.py inspect <dwg>          # 一次取得圖面資訊、各版面的物件數
    python cadcraft_tool.py shapes <dwg> --layer A # 封閉圖形的面積、周長、形心（唯讀）
    python cadcraft_tool.py texts <dwg> --contains 樓梯   # 找文字和它的位置（唯讀）
    python cadcraft_tool.py run <dwg> --cmd "layout.set {\"name\":\"Model\"}" --save <新檔>

只用 Python 標準庫。不記錄任何電腦的路徑；執行檔位置讀環境變數 CADCRAFT_CLI。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Windows 的 CreateProcess 指令列上限是 32767 字元，但傳給子程序時 JSON 裡的引號會被跳脫，
# 實際的指令列比算出來的長；30000 曾經超過上限（WinError 206），所以用 12000（實測可用）。
MAX_COMMAND_CHARS = 12000
DEFAULT_TIMEOUT = 120
CACHE_DIR = ".runtime/cadcraft"


class CadcraftError(RuntimeError):
    """cadcraft-cli 找不到、執行失敗、逾時，或回傳裡有指令錯誤。"""


# ---------------------------------------------------------------- 位置

def repo_root(start=None):
    """有 workspace.json 的資料夾。依序看環境變數 WS_ROOT、start、目前資料夾。找不到回傳 None。"""
    for origin in (os.environ.get("WS_ROOT"), start, os.getcwd()):
        if not origin:
            continue
        here = Path(origin).resolve()
        for candidate in (here, *here.parents):
            if (candidate / "workspace.json").is_file():
                return candidate
    return None


def find_cli():
    """執行檔位置：先讀 CADCRAFT_CLI，再找標準安裝位置，最後找 PATH。找不到就報錯，不猜。"""
    env = os.environ.get("CADCRAFT_CLI")
    if env:
        if Path(env).is_file():
            return env
        raise CadcraftError("環境變數 CADCRAFT_CLI 指到的檔案不存在：%s" % env)
    names = ("cadcraft-cli.exe", "cadcraft-cli")
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        for name in names:
            if base and (Path(base) / "ArtCraft" / "CADCraft" / name).is_file():
                return str(Path(base) / "ArtCraft" / "CADCraft" / name)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    raise CadcraftError("找不到 cadcraft-cli：設環境變數 CADCRAFT_CLI 指到執行檔。")


# ---------------------------------------------------------------- 呼叫

def call(args, timeout=DEFAULT_TIMEOUT):
    """執行一次 cadcraft-cli，回傳 stdout。退出碼不是 0 或逾時就報錯；不自動重試。"""
    argv = [find_cli()] + [str(a) for a in args]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise CadcraftError("cadcraft-cli 超過 %s 秒沒有結束（%s …）。先查原因再重試，同一步最多重試一次。"
                            % (timeout, " ".join(argv[1:3])))
    if r.returncode != 0:
        raise CadcraftError("cadcraft-cli 退出碼 %s：%s" % (r.returncode, (r.stderr or r.stdout)[-2000:]))
    return r.stdout


def cmd(command_id, **params):
    """一個 --cmd 參數。一律用等號形式，指令代號以 - 開頭（例如 -xref）時才不會被當成旗標。"""
    if not params:
        return "--cmd=%s" % command_id
    return "--cmd=%s %s" % (command_id, json.dumps(params, ensure_ascii=False))


def jsonl(stdout):
    """stdout 裡每一列 JSON。開頭可能有 BOM；不是 JSON 的列略過。"""
    out = []
    for line in stdout.lstrip("﻿").splitlines():
        line = line.strip()
        if line[:1] in ("{", "["):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def errors_in(results):
    """回傳裡帶 error 欄位的列。cadcraft-cli 的指令錯誤寫在 stdout，退出碼仍可能是 0。"""
    return [r for r in results if isinstance(r, dict) and r.get("error")]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------- 寫入保護

def _parts(path):
    return [p.lower() for p in Path(path).resolve().parts]


def is_raw(path):
    """work/<專案>/raw/ 底下的檔案：使用者給的來源，唯讀。"""
    parts = _parts(path)
    return any(parts[i] == "work" and parts[i + 2] == "raw" for i in range(len(parts) - 2))


def is_output(path):
    """work/<專案>/output/ 底下的檔案：交付成果，不覆寫。"""
    parts = _parts(path)
    return any(parts[i] == "work" and parts[i + 2] == "output" for i in range(len(parts) - 2))


def check_write(path):
    """寫入前的檢查：不寫進 raw/；output/ 裡已經有的檔案不覆寫。"""
    if is_raw(path):
        raise CadcraftError("不寫進 raw/（來源唯讀）：%s。複製到 working/ 再改。" % path)
    if is_output(path) and Path(path).exists():
        raise CadcraftError("output/ 裡已經有這個檔案，交付不覆寫：%s。用新的版本號。" % path)


def next_version(path):
    """沒用過的版本檔名：name_v01.ext 已存在就回傳 name_v02.ext，依此類推。"""
    p = Path(path)
    m = re.match(r"^(.*_v)(\d+)$", p.stem)
    stem, n, width = (m.group(1), int(m.group(2)), len(m.group(2))) if m else (p.stem + "_v", 1, 2)
    while True:
        candidate = p.with_name("%s%0*d%s" % (stem, width, n, p.suffix))
        if not candidate.exists():
            return candidate
        n += 1


# ---------------------------------------------------------------- 執行指令

def _batches(commands, restore, limit):
    batch, size = [], 0
    for c in commands:
        if batch and size + len(c) + 3 > limit:
            yield batch
            batch, size = list(restore), sum(len(x) + 3 for x in restore)
        batch.append(c)
        size += len(c) + 3
    if batch:
        yield batch


def run(dwg, commands, save=None, restore=(), timeout=DEFAULT_TIMEOUT, limit=MAX_COMMAND_CHARS):
    """對一張圖送出一串指令，回傳每個指令的結果（JSON 列）。

    dwg       要開的圖。只讀取（查詢、plot）時 save 留空，圖不會被改。
    commands  cmd() 做出來的指令。
    save      存到哪裡。可以等於 dwg（就地存）或是新檔。不能在 raw/，也不能覆寫 output/ 裡已有的檔案。
    restore   指令太長要分批時，第二批起每批開頭先重送的指令（例如目前版面、目前圖層）；
              每次呼叫都是新的工作階段，目前圖層和樣式不會留到下一批。

    任何一個指令回傳 error 就報錯並停止，後面的批次不送。分批時第一批存到 save，之後各批就地接著改。
    """
    dwg = str(dwg)
    commands = list(commands)
    if save is not None:
        save = str(save)
        if os.path.abspath(save) != os.path.abspath(dwg) or is_raw(save) or is_output(save):
            check_write(save)      # 就地存只允許在 working/ 的工作檔
    elif is_raw(dwg) and any(c.startswith(("--cmd=qsave", "--cmd=save ", "--cmd=saveas")) for c in commands):
        raise CadcraftError("不在 raw/ 的來源上存檔：%s" % dwg)
    results, source = [], dwg
    batches = list(_batches(commands, list(restore), limit))
    for i, batch in enumerate(batches):
        args = ["run", source] + batch
        if save is not None:
            args += ["--save", save, "--in-place"]
        elif len(batches) > 1:
            raise CadcraftError("指令總長超過 %s 字元需要分批，但沒有指定 save：分批之間的修改無法保留。" % limit)
        got = jsonl(call(args, timeout=timeout))
        bad = errors_in(got)
        if bad:
            raise CadcraftError("第 %s／%s 批有 %s 個指令失敗，第一個：%s"
                                % (i + 1, len(batches), len(bad), json.dumps(bad[0], ensure_ascii=False)[:600]))
        results += got
        if save is not None:
            source = save
    return results


def version():
    return call(["--version"], timeout=30).strip()


# ---------------------------------------------------------------- 指令目錄

def _cache_file(ver):
    root = repo_root(os.path.dirname(os.path.abspath(__file__)))
    if root is None:
        return None
    safe = re.sub(r"[^0-9A-Za-z._-]+", "_", ver)[:60] or "unknown"
    return root / CACHE_DIR / ("catalog-%s.json" % safe)


def catalog(refresh=False):
    """指令目錄（cadcraft-cli commands）。依版本存在 .runtime/cadcraft/，同一版本只問一次。"""
    cache = _cache_file(version())
    if cache and cache.is_file() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    raw = call(["commands"], timeout=60).lstrip("﻿")
    try:
        data = json.loads(raw)
    except ValueError:
        data = jsonl(raw)
        if len(data) == 1 and isinstance(data[0], list):
            data = data[0]
    if not isinstance(data, list) or not data:
        raise CadcraftError("commands 的輸出不是預期的指令清單，請直接看 cadcraft-cli commands 的輸出。")
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def find(keywords, entries=None):
    """指令目錄裡，代號、別名、名稱、選單或參數說明含有全部關鍵字的指令。"""
    entries = catalog() if entries is None else entries
    words = [w.lower() for w in keywords]
    hits = []
    for e in entries:
        text = json.dumps(e, ensure_ascii=False).lower()
        if all(w in text for w in words):
            hits.append(e)
    hits.sort(key=lambda e: (not any(w == str(e.get("id", "")).lower() for w in words), str(e.get("id", ""))))
    return hits


def describe(entry):
    flags = "".join([" [互動]" if entry.get("interactive") else "", "" if entry.get("enabled", True) else " [停用]"])
    alias = ("（別名 %s）" % "、".join(entry["aliases"])) if entry.get("aliases") else ""
    return "%s%s%s｜%s\n    %s" % (entry.get("id"), alias, flags, entry.get("label", ""), entry.get("params") or "（沒有參數）")


# ---------------------------------------------------------------- 指令列

def _doctor(_):
    cli = find_cli()
    ver = version()
    cache = _cache_file(ver)
    print("cadcraft-cli：%s" % cli)
    print("版本：%s" % ver)
    print("指令目錄快取：%s" % ("有（%s）" % cache if cache and cache.is_file() else "還沒有，第一次 find 會建立"))
    print("提醒：版本和專案 PROJECT 記的不一樣時，先更新 PROJECT，版本相關的案例要重新查證。")


def _find(a):
    hits = find(a.keywords, catalog(refresh=a.refresh))
    if not hits:
        print("沒有符合的指令：%s" % " ".join(a.keywords))
        return 1
    for e in hits[:a.limit]:
        print(describe(e))
    if len(hits) > a.limit:
        print("…還有 %s 個，加關鍵字縮小範圍，或用 --limit。" % (len(hits) - a.limit))
    return 0


def _inspect(a):
    report = {"path": a.dwg, "sha256": sha256(a.dwg), "version": version()}
    info = jsonl(call(["info", a.dwg], timeout=a.timeout))
    report["info"] = info[0] if len(info) == 1 else info
    layouts = a.layout or ["Model"]
    for name in layouts:
        got = run(a.dwg, [cmd("layout.set", name=name), cmd("entities", limit=a.limit)], timeout=a.timeout)
        ents = next((g["entities"] for g in reversed(got) if isinstance(g, dict) and "entities" in g), None)
        if ents is None:
            report.setdefault("layouts", {})[name] = "沒有取得 entities，請看原始輸出"
            continue
        by_layer, by_type = {}, {}
        for e in ents:
            by_layer[e.get("layer")] = by_layer.get(e.get("layer"), 0) + 1
            by_type[e.get("type")] = by_type.get(e.get("type"), 0) + 1
        report.setdefault("layouts", {})[name] = {
            "count": len(ents), "reached_limit": len(ents) >= a.limit, "by_layer": by_layer, "by_type": by_type}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


def _query(a):
    params = {k: v for k, v in (("layer", a.layer), ("type", getattr(a, "type", None)),
                                 ("contains", getattr(a, "contains", None)), ("limit", a.limit)) if v is not None}
    if a.window:
        x0, y0, x1, y1 = a.window
        params["window"] = [[x0, y0], [x1, y1]]
    got = run(a.dwg, [cmd("layout.set", name=a.layout), cmd(a.action, **params)], timeout=a.timeout)
    answer = got[-1] if got else None
    if not isinstance(answer, dict) or set(answer) <= {"command", "ok"}:
        raise CadcraftError("%s 沒有回傳結果：這個版本可能沒有這個指令，用 find %s 確認。" % (a.action, a.action))
    print(json.dumps(answer, ensure_ascii=False, indent=1))
    return 0


def _run(a):
    commands = []
    for c in a.cmd:
        cid, _, params = c.strip().partition(" ")
        commands.append(cmd(cid, **json.loads(params)) if params.strip() else cmd(cid))
    for r in run(a.dwg, commands, save=a.save, timeout=a.timeout):
        print(json.dumps(r, ensure_ascii=False))
    if a.save:
        print(json.dumps({"saved": a.save, "sha256": sha256(a.save)}, ensure_ascii=False))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="cadcraft-cli 的共用入口")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor", help="執行檔、版本、指令目錄快取").set_defaults(func=_doctor)
    f = sub.add_parser("find", help="在指令目錄裡找指令")
    f.add_argument("keywords", nargs="+")
    f.add_argument("--limit", type=int, default=12)
    f.add_argument("--refresh", action="store_true", help="重新向 cadcraft-cli 取得指令目錄")
    f.set_defaults(func=_find)
    i = sub.add_parser("inspect", help="圖面資訊和各版面的物件數（唯讀）")
    i.add_argument("dwg")
    i.add_argument("--layout", action="append", help="要看的版面，可以重複；預設 Model")
    i.add_argument("--limit", type=int, default=100000)
    i.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    i.set_defaults(func=_inspect)
    for name, text in (("shapes", "封閉圖形的面積、周長、形心（唯讀）"), ("texts", "文字內容和位置（唯讀）")):
        q = sub.add_parser(name, help=text)
        q.add_argument("dwg")
        q.add_argument("--layout", default="Model")
        q.add_argument("--layer")
        q.add_argument("--window", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
        q.add_argument("--limit", type=int)
        q.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
        if name == "shapes":
            q.add_argument("--type")
        else:
            q.add_argument("--contains")
        q.set_defaults(func=_query)
    r = sub.add_parser("run", help="送出指令；有錯就停")
    r.add_argument("dwg")
    r.add_argument("--cmd", action="append", required=True, help='指令代號加 JSON 參數，例如 "layout.set {\\"name\\":\\"Model\\"}"')
    r.add_argument("--save", help="存到哪裡；留空就不存（唯讀）")
    r.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    r.set_defaults(func=_run)
    a = p.parse_args(argv)
    try:
        return a.func(a) or 0
    except CadcraftError as e:
        print("錯誤：%s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
