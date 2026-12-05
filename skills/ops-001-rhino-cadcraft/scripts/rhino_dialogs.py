#!/usr/bin/env python3
"""找出擋住 Rhino 的對話框，並只關掉白名單裡列出的那幾種。只能在 Windows 執行，只用 Python 標準庫。

Rhino MCP 的呼叫逾時、空回傳，或 spawn_slot 回報 startup_timeout 時，多半是 Rhino 跳了一個視窗在等人按。
這支腳本從外面讀 Rhino 程序的視窗（標題、文字、按鈕），讓 agent 能回報「是哪個視窗」；
白名單（同資料夾的 rhino_dialog_whitelist.json）裡的視窗才會被關掉，其餘一律只回報、不處理。

    py rhino_dialogs.py list                     # 列出 Rhino 目前的視窗（唯讀）
    py rhino_dialogs.py dismiss                  # 關掉符合白名單的對話框，其餘列出
    py rhino_dialogs.py dismiss --dry-run        # 只說會做什麼
    py rhino_dialogs.py watch --seconds 150      # 持續看，新出現的對話框符合白名單就關（spawn_slot 之前在背景啟動）
    py rhino_dialogs.py watch --seconds 150 --no-dismiss   # 只記錄
    py rhino_dialogs.py esc --pid 28544          # 腳本空回傳、又沒有對話框時，對這個 Rhino 的主視窗送一次 Esc

關閉的方式是 UI Automation（介面自動化）直接觸發按鈕，或送 WM_CLOSE（等於按右上角的 X）；不移動滑鼠。
唯一送按鍵的是 esc：流程規則允許（slot 的腳本卡住時，在 Rhino 按 Esc 就恢復）。只對 --pid 指定的
Rhino 主視窗用 PostMessage 送 Esc（不搶焦點、不用全域鍵盤模擬），那個程序有對話框時不送。
輸出都是 JSON。退出碼：0 正常；1 有對話框不在白名單、沒有處理（list 不適用）；2 用法或環境錯誤。
"""
import argparse
import base64
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_WHITELIST = os.path.join(HERE, "rhino_dialog_whitelist.json")
DEFAULT_PROCESS = "Rhino.exe"
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
VK_ESCAPE = 0x1B
BM_CLICK = 0x00F5
GW_OWNER = 4
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


# ---------- 比對（純邏輯，任何作業系統都能測） ----------

def norm(text):
    """按鈕和標題的比對用：去掉頭尾空白和 Win32 的快速鍵記號 &。"""
    return (text or "").replace("&", "").strip()


def match_rule(window, rules):
    """回傳第一條符合的白名單規則，沒有就回傳 None。

    規則要全部成立：title 完全相同；text_contains 的每一段都出現在視窗的文字裡。
    視窗的文字讀不到（texts 是空的）而規則有 text_contains 時不算符合：寧可不關。
    """
    title = norm(window.get("title"))
    blob = "\n".join(window.get("texts") or [])
    for rule in rules:
        if norm(rule.get("title")) != title:
            continue
        needles = rule.get("text_contains") or []
        if not needles or any(n not in blob for n in needles):
            continue
        return rule
    return None


def load_whitelist(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    rules = data.get("rules", [])
    for r in rules:
        action = r.get("action") or {}
        if not r.get("id") or not r.get("title") or not r.get("text_contains"):
            raise ValueError(f"白名單規則要有 id、title、text_contains：{r}")
        if not (action.get("button") or action.get("close") is True):
            raise ValueError(f"白名單規則的 action 要是 button 或 close：{r.get('id')}")
    return rules


def is_main(window):
    return not window.get("owner") and "Rhino" in (window.get("title") or "")


# ---------- Win32：列出視窗 ----------

def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetWindow.restype = wintypes.HWND
    u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.IsWindow.argtypes = [wintypes.HWND]
    u.GetParent.restype = wintypes.HWND
    u.GetParent.argtypes = [wintypes.HWND]
    u.GetDlgCtrlID.argtypes = [wintypes.HWND]
    return u


def _process_name(pid, cache):
    if pid in cache:
        return cache[pid]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                             ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    name = ""
    h = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if h:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            name = os.path.basename(buf.value)
        k.CloseHandle(h)
    cache[pid] = name
    return name


def list_windows(process=DEFAULT_PROCESS):
    """這個程序名稱底下所有看得見的最上層視窗。不讀內容，很快。"""
    u = _user32()
    out, cache = [], {}
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not u.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if _process_name(pid.value, cache).lower() != process.lower():
            return True
        title = ctypes.create_unicode_buffer(512)
        u.GetWindowTextW(hwnd, title, 512)
        cls = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(hwnd, cls, 256)
        rect = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(rect))
        w = {"hwnd": int(hwnd), "pid": pid.value, "title": title.value, "class": cls.value,
             "enabled": bool(u.IsWindowEnabled(hwnd)), "owner": int(u.GetWindow(hwnd, GW_OWNER) or 0),
             "size": [rect.right - rect.left, rect.bottom - rect.top]}
        w["kind"] = "main" if is_main(w) else "dialog"
        out.append(w)
        return True

    u.EnumWindows(proc_type(cb), 0)
    return out


def dialogs_of(windows):
    """主視窗以外、有標題、有面積的視窗。沒有標題的多半是工具提示或浮動面板的殼。"""
    return [w for w in windows if w["kind"] == "dialog" and w["title"].strip() and min(w["size"]) > 0]


# ---------- UI Automation：讀文字、按按鈕（經 Windows 內建的 PowerShell） ----------

_PS_COMMON = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$root = $A::FromHandle([IntPtr]__HWND__)
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
"""

_PS_READ = _PS_COMMON + r"""
$items = @()
foreach ($e in $all) {
  $n = $e.Current.Name
  if ($n) { $items += [pscustomobject]@{ name = $n; type = $e.Current.ControlType.ProgrammaticName -replace '^ControlType\.', '' } }
  if ($items.Count -ge 300) { break }
}
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -Compress -InputObject @($items))))
"""

_PS_INVOKE = _PS_COMMON + r"""
$want = '__BUTTON__'
$hit = $null
foreach ($e in $all) {
  if ($e.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and (($e.Current.Name -replace '&', '').Trim() -eq $want)) { $hit = $e; break }
}
if (-not $hit) { 'NOT_FOUND'; exit 0 }
$hit.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
'INVOKED'
"""


def _powershell(script, timeout=20):
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                       capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


def win32_children(hwnd):
    """傳統視窗（Win32、MFC、WinForms）的子控制項：[(hwnd, 類別, 文字)]。WPF 的視窗沒有子控制項，回傳空的。"""
    u = _user32()
    out = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(child, _):
        if u.IsWindowVisible(child):
            text = ctypes.create_unicode_buffer(2048)
            u.GetWindowTextW(child, text, 2048)
            cls = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(child, cls, 256)
            if text.value.strip():
                out.append((int(child), cls.value, text.value))
        return True

    u.EnumChildWindows(hwnd, proc_type(cb), 0)
    return out


def read_content(hwnd):
    """視窗裡的文字和按鈕。回傳 (texts, buttons, button_hwnds, 錯誤訊息)。

    先讀 Win32 子控制項（快，文字正確）；讀不到（WPF 之類）才用 UI Automation。
    button_hwnds 是 {按鈕文字: hwnd}，只有 Win32 讀到的按鈕才有。
    """
    kids = win32_children(hwnd)
    if kids:
        handles = {norm(t): h for h, c, t in kids if "button" in c.lower()}
        return [t for _, _, t in kids], list(handles), handles, None
    try:
        code, out, err = _powershell(_PS_READ.replace("__HWND__", str(int(hwnd))))
    except subprocess.TimeoutExpired:
        return [], [], {}, "讀取視窗內容逾時"
    if code != 0 or not out:
        return [], [], {}, "讀不到視窗內容"
    try:
        items = json.loads(base64.b64decode(out).decode("utf-8"))
    except ValueError:
        return [], [], {}, "視窗內容不是 JSON"
    if isinstance(items, dict):
        items = [items]
    texts = [i["name"] for i in items]
    buttons = [norm(i["name"]) for i in items if i.get("type") == "Button"]
    return texts, buttons, {}, None


def click_button(hwnd, button, button_hwnds=None):
    """觸發按鈕：Win32 按鈕送 WM_COMMAND（等於按鈕通知父視窗被按了），不行再送 BM_CLICK；其餘用 UI Automation。"""
    child = (button_hwnds or {}).get(norm(button))
    if child:
        u = _user32()
        u.PostMessageW(u.GetParent(child), WM_COMMAND, u.GetDlgCtrlID(child) & 0xFFFF, child)
        if still_open(hwnd, 1.5):
            u.PostMessageW(child, BM_CLICK, 0, 0)
        return True, None
    script = _PS_INVOKE.replace("__HWND__", str(int(hwnd))).replace("__BUTTON__", norm(button).replace("'", "''"))
    try:
        code, out, err = _powershell(script)
    except subprocess.TimeoutExpired:
        return False, "按按鈕逾時"
    if code == 0 and out.endswith("INVOKED"):
        return True, None
    return False, "找不到按鈕" if "NOT_FOUND" in out else "按鈕沒有反應"


def close_window(hwnd):
    return bool(_user32().PostMessageW(hwnd, WM_CLOSE, 0, 0)), None


def still_open(hwnd, wait=3.0):
    u = _user32()
    end = time.time() + wait
    while time.time() < end:
        if not u.IsWindow(hwnd) or not u.IsWindowVisible(hwnd):
            return False
        time.sleep(0.2)
    return True


# ---------- 動作 ----------

def describe(window):
    texts, buttons, handles, err = read_content(window["hwnd"])
    window = dict(window, texts=texts, buttons=buttons, button_hwnds=handles)
    if err:
        window["read_error"] = err
    return window


def handle(window, rules, dry_run=False):
    """處理一個已經讀過內容的對話框，回傳結果。不在白名單的不碰。"""
    res = {"hwnd": window["hwnd"], "pid": window["pid"], "title": window["title"],
           "buttons": window.get("buttons", []), "texts": (window.get("texts") or [])[:12]}
    rule = match_rule(window, rules)
    if rule is None:
        res.update(result="not_whitelisted", note="不在白名單，沒有處理；請使用者看 Rhino 視窗")
        return res
    action = rule["action"]
    res.update(rule=rule["id"], action=action)
    if dry_run:
        res["result"] = "would_dismiss"
        return res
    if action.get("button"):
        ok, err = click_button(window["hwnd"], action["button"], window.get("button_hwnds"))
    else:
        ok, err = close_window(window["hwnd"])
    if not ok:
        res.update(result="failed", note=err)
    elif still_open(window["hwnd"]):
        res.update(result="failed", note="動作送出了，視窗還在")
    else:
        res["result"] = "dismissed"
    return res


def cmd_list(args):
    windows = [describe(w) if w["kind"] == "dialog" and w["title"].strip() else w for w in list_windows(args.process)]
    print(json.dumps({"process": args.process, "windows": windows,
                      "dialogs": len(dialogs_of(windows))}, ensure_ascii=False, indent=1))
    return 0


def cmd_dismiss(args):
    rules = load_whitelist(args.whitelist)
    results = [handle(describe(w), rules, args.dry_run) for w in dialogs_of(list_windows(args.process))]
    print(json.dumps({"process": args.process, "results": results}, ensure_ascii=False, indent=1))
    return 1 if any(r["result"] in ("not_whitelisted", "failed") for r in results) else 0


def cmd_watch(args):
    rules = load_whitelist(args.whitelist)
    seen, events = set(), []
    end = time.time() + args.seconds

    def emit(ev):
        ev["t"] = time.strftime("%H:%M:%S")
        events.append(ev)
        line = json.dumps(ev, ensure_ascii=False)
        if args.log:                          # 先寫檔：輸出端出錯時紀錄還在
            with open(args.log, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        print(line, flush=True)

    emit({"event": "start", "process": args.process, "seconds": args.seconds, "dismiss": not args.no_dismiss})
    while time.time() < end:
        for w in dialogs_of(list_windows(args.process)):
            if w["hwnd"] in seen:
                continue
            time.sleep(0.5)                   # 視窗剛出現時內容可能還沒畫好
            w = describe(w)
            if not w["texts"]:
                time.sleep(1.0)
                w = describe(w)
            seen.add(w["hwnd"])
            emit(dict(handle(w, rules, dry_run=args.no_dismiss), event="dialog"))
        time.sleep(args.interval)
    bad = [e for e in events if e.get("result") in ("not_whitelisted", "failed")]
    emit({"event": "end", "dialogs": len(events) - 1, "unhandled": len(bad)})
    return 1 if bad else 0


def esc_plan(windows, pid):
    """決定 esc 要送給哪個視窗（純邏輯，可測）。回傳 (主視窗或 None, 拒絕原因或 None)。"""
    mine = [w for w in windows if w["pid"] == pid]
    if not mine:
        return None, "找不到這個 PID 的 Rhino 視窗"
    if dialogs_of(mine):
        return None, "這個 Rhino 開著對話框：先用 list 看，照白名單處理或回報使用者，不送 Esc"
    mains = [w for w in mine if w["kind"] == "main"]
    if len(mains) != 1:
        return None, "這個 PID 的主視窗不是剛好一個（%d 個）" % len(mains)
    return mains[0], None


def cmd_esc(args):
    target, why = esc_plan(list_windows(args.process), args.pid)
    if target is None:
        print(json.dumps({"pid": args.pid, "result": "refused", "note": why}, ensure_ascii=False))
        return 1
    u = _user32()
    ok = u.PostMessageW(target["hwnd"], WM_KEYDOWN, VK_ESCAPE, 0x00010001) and \
        u.PostMessageW(target["hwnd"], WM_KEYUP, VK_ESCAPE, 0xC0010001)
    print(json.dumps({"pid": args.pid, "hwnd": target["hwnd"], "title": target["title"],
                      "result": "sent" if ok else "failed",
                      "note": "送出一次 Esc；接著用 run_python 送 print 確認，仍是空的就停止並請使用者在 Rhino 按 Esc"},
                     ensure_ascii=False))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="找出並（依白名單）關掉擋住 Rhino 的對話框")
    ap.add_argument("--process", default=DEFAULT_PROCESS, help="程序名稱，預設 Rhino.exe（測試時才改）")
    ap.add_argument("--whitelist", default=DEFAULT_WHITELIST)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    d = sub.add_parser("dismiss")
    d.add_argument("--dry-run", action="store_true")
    w = sub.add_parser("watch")
    w.add_argument("--seconds", type=float, default=150)
    w.add_argument("--interval", type=float, default=1.0)
    w.add_argument("--no-dismiss", action="store_true")
    w.add_argument("--log", help="把每一筆事件也寫進這個檔案")
    e = sub.add_parser("esc")
    e.add_argument("--pid", type=int, required=True, help="slot 的 Rhino PID（list_slots 看得到）")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):   # 主控台編碼（cp932、cp950）印不出某些中文字時不要因此中斷
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if os.name != "nt":
        print(json.dumps({"error": "只能在 Windows 執行"}, ensure_ascii=False))
        return 2
    try:
        return {"list": cmd_list, "dismiss": cmd_dismiss, "watch": cmd_watch, "esc": cmd_esc}[args.cmd](args)
    except (OSError, ValueError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
