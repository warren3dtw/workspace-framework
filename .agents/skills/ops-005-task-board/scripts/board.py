#!/usr/bin/env python3
"""看板：使用者自己的待辦，資料是 docs/BOARD.md（純文字、進 git）。只用 Python 標準庫。

用法：python scripts/ws.py board [子指令]
     （ws.py 會轉給這支腳本；也可以直接跑 python skills/ops-005-task-board/scripts/board.py [子指令]）

  （不加子指令）                     印出看板，每張卡片前面是編號
  add <專案代號|-> "內容" [--to 欄] [--top]
                                     新增一張卡片（預設放在「待辦」最下面；還沒確定要做的用 --to 可能新增；- 表示不屬於任何專案）
  move <編號> <欄> [--top]           把卡片移到另一欄（預設放最下面）
  rm <編號>                          刪除卡片
  open [--port 8765] [--no-browser]  在本機開網頁看板：拖曳換欄、新增、改字、刪除，直接寫回 docs/BOARD.md
  sync                               和 GitHub 同步：只 commit docs/BOARD.md，取回遠端的變更，再 push

檔案格式：五個「## 欄名」標題是五欄（可能新增、待辦、進行中、待審查、完成），標題底下一行一張卡片「- [專案代號] 內容」。
"""
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

def find_root():
    """repo 的根目錄：從這支腳本往上找到有 workspace.json 的資料夾（主版本和安裝的副本都適用）。"""
    here = Path(__file__).resolve()
    for folder in here.parents:
        if (folder / "workspace.json").is_file():
            return folder
    return Path.cwd()


ROOT = find_root()
REL = "docs/BOARD.md"
BOARD = Path(os.environ["WS_BOARD"]) if os.environ.get("WS_BOARD") else ROOT / REL
LANES = ["可能新增", "待辦", "進行中", "待審查", "完成"]
DEFAULT_LANE = "待辦"
CARD = re.compile(r"^(?:\[([^\]]+)\]\s*)?(.*)$")
LOCK = threading.Lock()

HEADER = """# 看板

使用者自己的待辦。內容由使用者決定：新增、刪除、改字、調順序、移到「完成」，都只有使用者能做，或是使用者叫 agent 照原話做。agent 只在開始做和做完時，把卡片移到「進行中」和「待審查」。

- 一行一張卡片：`- [專案代號] 內容`；不屬於任何專案就不寫方括號。越上面越優先。
- 五個標題是五欄，不要改名。「可能新增」放還沒確定要不要做的事，確定要做再移到「待辦」。把那一行搬到另一個標題底下就是換欄。
- 在電腦上用 `python scripts/ws.py board open` 開網頁看板，用 `python scripts/ws.py board sync` 和 GitHub 同步。
"""


# ---------------- 讀寫 ----------------
def load():
    """回傳 (標題前的文字行, {欄名: [原始行]})。欄裡以「- 」開頭的行是卡片，其他行原樣保留。"""
    head, lanes, cur = [], {name: [] for name in LANES}, None
    text = BOARD.read_text(encoding="utf-8") if BOARD.is_file() else HEADER
    for line in text.splitlines():
        m = re.match(r"^## (.+?)\s*$", line)
        if m:
            cur = m.group(1)
            lanes.setdefault(cur, [])
        elif cur is None:
            head.append(line)
        elif line.strip():
            lanes[cur].append(line.rstrip())
    return head, lanes


def save(head, lanes):
    out = "\n".join(head).rstrip() + "\n"
    for name, lines in lanes.items():
        out += f"\n## {name}\n\n" + "".join(l + "\n" for l in lines)
    BOARD.parent.mkdir(parents=True, exist_ok=True)
    with open(BOARD, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)


def is_card(line):
    return line.startswith("- ")


def cards_of(lines):
    return [l[2:].strip() for l in lines if is_card(l)]


def numbered(lanes):
    """[(編號, 欄名, 卡片文字)]，編號從 1 開始，照欄的順序、由上到下。"""
    out, n = [], 0
    for name, lines in lanes.items():
        for text in cards_of(lines):
            n += 1
            out.append((n, name, text))
    return out


def projects():
    try:
        cfg = json.loads((ROOT / "workspace.json").read_text(encoding="utf-8"))
        return [p["id"] for p in cfg.get("projects", [])]
    except (OSError, ValueError, KeyError):
        return []


def as_json():
    _, lanes = load()
    return {"lanes": [{"name": n, "cards": cards_of(l)} for n, l in lanes.items()], "projects": projects()}


# ---------------- 改動 ----------------
def clean(text):
    text = " ".join(str(text).split())
    if not text:
        raise ValueError("卡片內容是空的")
    return text


def find(lines, text):
    for i, line in enumerate(lines):
        if is_card(line) and line[2:].strip() == text:
            return i
    raise ValueError(f"找不到這張卡片（可能已經被改過，重新整理再試）：{text}")


def lane_of(lanes, name):
    if name not in lanes:
        raise ValueError(f"沒有「{name}」這一欄；有的欄：{'、'.join(lanes)}")
    return lanes[name]


def insert(lines, text, before=None, top=False):
    if before:
        lines.insert(find(lines, before), "- " + text)
    elif top:
        lines.insert(0, "- " + text)
    else:
        lines.append("- " + text)


def apply(op):
    """套用一個改動並存檔。op 是 dict：add、move、edit、rm。"""
    with LOCK:
        head, lanes = load()
        kind = op.get("op")
        if kind == "add":
            insert(lane_of(lanes, op.get("lane", DEFAULT_LANE)), clean(op.get("text", "")), top=op.get("top", False))
        elif kind == "move":
            src, text = lane_of(lanes, op["lane"]), op["text"]
            dst = lane_of(lanes, op["to"])
            if op.get("before") == text:
                return
            del src[find(src, text)]
            insert(dst, text, before=op.get("before"), top=op.get("top", False))
        elif kind == "edit":
            lines = lane_of(lanes, op["lane"])
            lines[find(lines, op["text"])] = "- " + clean(op.get("new", ""))
        elif kind == "rm":
            lines = lane_of(lanes, op["lane"])
            del lines[find(lines, op["text"])]
        else:
            raise ValueError(f"不認得的動作：{kind}")
        save(head, lanes)


# ---------------- 指令 ----------------
def flag(args, name):
    if name in args:
        args.remove(name)
        return True
    return False


def option(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 >= len(args):
            sys.exit(f"{name} 後面要接值")
        value = args[i + 1]
        del args[i:i + 2]
        return value
    return default


def show(done_limit=5):
    _, lanes = load()
    n = 0
    for name, lines in lanes.items():
        cards = cards_of(lines)
        print(f"== {name}（{len(cards)}）")
        hidden = len(cards) - done_limit if name == "完成" and done_limit and len(cards) > done_limit else 0
        for i, text in enumerate(cards):
            n += 1
            if i < hidden:
                continue
            print(f"  {n:>3}  {text}")
        if hidden:
            print(f"       （較早完成的 {hidden} 張沒有列出；--all 全部列出）")


def summary():
    """給 ws.py status 用的幾行；沒有看板檔或沒有卡片就回傳空的。"""
    if not BOARD.is_file():
        return []
    _, lanes = load()
    counts = {n: cards_of(l) for n, l in lanes.items()}
    if not any(counts.values()):
        return []
    out = [f"== 看板（{REL}）｜" + "、".join(f"{n} {len(c)}" for n, c in counts.items())]
    for name in ("進行中", "待審查"):
        for text in counts.get(name, []):
            out.append(f"  {name}：{text[:100]}")
    for text in counts.get("待辦", [])[:5]:
        out.append(f"  待辦：{text[:100]}")
    if len(counts.get("待辦", [])) > 5:
        out.append(f"  （待辦還有 {len(counts['待辦']) - 5} 張：python scripts/ws.py board）")
    return out


def card_by_number(number):
    _, lanes = load()
    for n, name, text in numbered(lanes):
        if str(n) == str(number):
            return name, text
    sys.exit(f"沒有編號 {number} 的卡片；先跑 python scripts/ws.py board 看編號")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")


def sync():
    """回傳 (成功與否, [說明行])。只處理 docs/BOARD.md，不幫忙推別的變更。"""
    log = []
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch != "main":
        return False, [f"現在在分支 {branch}，不是 main；sync 只在 main 上做。"]
    r = git("fetch", "origin", "main")
    if r.returncode:
        return False, ["git fetch 失敗：" + r.stderr.strip()]
    names = git("log", "origin/main..HEAD", "--name-only", "--pretty=format:").stdout.splitlines()
    others = sorted({n.strip() for n in names if n.strip() and n.strip() != REL})
    if others:
        return False, ["本機有還沒 push 的 commit 動到看板以外的檔案，sync 不會替你把它們推上去：",
                       *[f"  {n}" for n in others[:10]], "先把那些 commit push 上去，再跑一次 sync。"]
    if git("status", "--porcelain", "--", REL).stdout.strip():
        git("add", "--", REL)
        r = git("commit", "-m", "看板：更新待辦", "--", REL)
        if r.returncode:
            return False, ["git commit 失敗：" + (r.stderr.strip() or r.stdout.strip())]
        log.append("已 commit 本機的看板變更。")
    behind = int(git("rev-list", "--count", "HEAD..origin/main").stdout.strip() or 0)
    if behind:
        r = git("pull", "--rebase", "--autostash", "origin", "main")
        if r.returncode:
            git("rebase", "--abort")
            return False, log + ["取回遠端變更時衝突，已經取消、本機沒有變動。兩邊可能改了同一張卡片，請 agent 幫忙合併。", r.stderr.strip()[-400:]]
        log.append(f"已取回遠端的 {behind} 個 commit。")
    ahead = int(git("rev-list", "--count", "origin/main..HEAD").stdout.strip() or 0)
    if ahead:
        r = git("push", "origin", "HEAD:main")
        if r.returncode:
            return False, log + ["git push 失敗：" + r.stderr.strip()[-400:]]
        log.append("已 push 到 GitHub。")
    if not log:
        log.append("本機和 GitHub 的看板一樣，沒有要同步的。")
    return True, log


# ---------------- 網頁 ----------------
PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Board</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--bg:#f4f5f7;--col:#e9ebef;--card:#fff;--ink:#1f2328;--dim:#667085;--line:#d5d9e0;--accent:#2f6feb;--warn:#b42318}
@media (prefers-color-scheme:dark){:root{--bg:#15171a;--col:#1e2126;--card:#2a2e35;--ink:#e6e8eb;--dim:#9aa3b0;--line:#3a3f48;--accent:#6ea0ff;--warn:#ff8a7a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 "Segoe UI","Microsoft JhengHei",system-ui,sans-serif}
header{display:flex;gap:12px;align-items:center;padding:12px 16px;flex-wrap:wrap}
h1{font-size:18px;margin:0 8px 0 0}
select,input,button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:5px 8px}
button{cursor:pointer}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
#msg{color:var(--dim);font-size:13px;white-space:pre-line;flex:1;min-width:200px}
#msg.bad{color:var(--warn)}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;padding:0 16px 24px;align-items:start}
.lane{background:var(--col);border-radius:10px;padding:10px;min-height:120px}
.lane.over{outline:2px dashed var(--accent)}
.lane h2{font-size:14px;margin:0 0 8px;display:flex;justify-content:space-between;color:var(--dim)}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-bottom:8px;cursor:grab;overflow-wrap:anywhere}
.card.dragging{opacity:.4}
.card.before{border-top:3px solid var(--accent)}
.chip{display:inline-block;font-size:12px;border-radius:10px;padding:0 8px;margin-right:6px;color:#fff}
.tools{display:flex;gap:6px;justify-content:flex-end;margin-top:4px}
.tools button{font-size:12px;padding:1px 8px;color:var(--dim);border-color:transparent;background:transparent}
.tools button:hover{border-color:var(--line)}
.tools button.sure{color:var(--warn);border-color:var(--warn)}
.add{display:flex;gap:6px;margin-top:4px}
.add select{max-width:40%}
.add input,.card input{flex:1;min-width:0;width:100%}
</style></head><body>
<header><h1>Board</h1>
<label>Project <select id="filter"></select></label>
<button id="sync" class="primary">Sync to GitHub</button>
<span id="msg"></span></header>
<main id="board"></main>
<script>
const TOKEN="__TOKEN__";
let state={lanes:[],projects:[]},filter="",drag=null;
const LANE_EN={"可能新增":"Maybe","待辦":"To do","進行中":"In progress","待審查":"In review","完成":"Done"};
const $=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e};
const split=s=>{const m=s.match(/^\[([^\]]+)\]\s*(.*)$/);return m?{p:m[1],t:m[2]}:{p:"",t:s}};
const hue=s=>{let h=0;for(const ch of s)h=(h*31+ch.codePointAt(0))%360;return h};
function note(text,bad){const m=document.getElementById("msg");m.textContent=text||"";m.className=bad?"bad":""}
async function load(){state=await (await fetch("/api/board")).json();render()}
async function post(path,body){
  const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-Token":TOKEN},body:JSON.stringify(body||{})});
  return r.json()}
async function op(o){const j=await post("/api/op",o);note(j.error||"",!!j.error);if(j.board)state=j.board;render()}
function render(){
  const sel=document.getElementById("filter");sel.replaceChildren();
  const used=new Set(state.projects);state.lanes.forEach(l=>l.cards.forEach(c=>{const p=split(c).p;if(p)used.add(p)}));
  [["","All"],...[...used].map(p=>[p,p]),["-","(no project)"]].forEach(([v,t])=>{const o=$("option","",t);o.value=v;sel.append(o)});
  sel.value=filter;
  const board=document.getElementById("board");board.replaceChildren();
  for(const lane of state.lanes){
    const col=$("section","lane");
    const shown=lane.cards.filter(c=>{const p=split(c).p;return !filter||(filter==="-"?!p:p===filter)});
    const h=$("h2");h.append($("span","",LANE_EN[lane.name]||lane.name),$("span","",String(shown.length)));col.append(h);
    for(const raw of shown)col.append(cardEl(lane.name,raw));
    const add=$("form","add"),ps=$("select"),inp=$("input");
    [["","—"],...state.projects.map(p=>[p,p])].forEach(([v,t])=>{const o=$("option","",t);o.value=v;ps.append(o)});
    if(filter&&filter!=="-")ps.value=filter;
    inp.placeholder="Add a card, press Enter";add.append(ps,inp);
    add.onsubmit=e=>{e.preventDefault();const t=inp.value.trim();if(t)op({op:"add",lane:lane.name,text:(ps.value?"["+ps.value+"] ":"")+t})};
    col.append(add);
    col.ondragover=e=>{e.preventDefault();col.classList.add("over")};
    col.ondragleave=()=>col.classList.remove("over");
    col.ondrop=e=>{e.preventDefault();col.classList.remove("over");if(drag){const d=drag;drag=null;op({op:"move",lane:d.lane,text:d.raw,to:lane.name})}};
    board.append(col)}
}
function cardEl(lane,raw){
  const {p,t}=split(raw),el=$("div","card");el.draggable=true;
  const body=$("div");
  if(p){const chip=$("span","chip",p);chip.style.background=`hsl(${hue(p)} 45% 42%)`;body.append(chip)}
  body.append($("span","",t));
  const tools=$("div","tools"),ed=$("button","","Edit"),rm=$("button","","Delete");
  ed.onclick=()=>{const inp=$("input");inp.value=raw;body.replaceChildren(inp);el.draggable=false;inp.focus();
    inp.onkeydown=e=>{if(e.key==="Enter"){const v=inp.value.trim();if(v&&v!==raw)op({op:"edit",lane,text:raw,new:v});else render()}else if(e.key==="Escape")render()}};
  rm.onclick=()=>{if(rm.classList.contains("sure"))op({op:"rm",lane,text:raw});else{rm.classList.add("sure");rm.textContent="Confirm delete";setTimeout(()=>{rm.classList.remove("sure");rm.textContent="Delete"},3000)}};
  tools.append(ed,rm);el.append(body,tools);
  el.ondragstart=e=>{drag={lane,raw};el.classList.add("dragging");e.dataTransfer.effectAllowed="move";e.dataTransfer.setData("text/plain",raw)};
  el.ondragend=()=>el.classList.remove("dragging");
  el.ondragover=e=>{e.preventDefault();e.stopPropagation();el.classList.add("before")};
  el.ondragleave=()=>el.classList.remove("before");
  el.ondrop=e=>{e.preventDefault();e.stopPropagation();el.classList.remove("before");if(drag){const d=drag;drag=null;op({op:"move",lane:d.lane,text:d.raw,to:lane,before:raw})}};
  return el}
document.getElementById("filter").onchange=e=>{filter=e.target.value;render()};
document.getElementById("sync").onclick=async()=>{note("Syncing…");const j=await post("/api/sync");note((j.log||[j.error||""]).join("\n"),!j.ok);if(j.board)state=j.board;render()};
window.addEventListener("focus",load);
load();
</script></body></html>
"""


def serve(port, open_browser):
    token = secrets.token_urlsafe(16)
    page = PAGE.replace("__TOKEN__", token).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, ctype="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                self.reply(200, page, "text/html; charset=utf-8")
            elif self.path == "/api/board":
                self.reply(200, as_json())
            else:
                self.reply(404, {"error": "沒有這個位置"})

        def do_POST(self):
            if self.headers.get("X-Token") != token:
                return self.reply(403, {"error": "這個頁面過期了，重新整理"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(size) or b"{}")
                if self.path == "/api/op":
                    apply(body)
                    self.reply(200, {"board": as_json()})
                elif self.path == "/api/sync":
                    ok, log = sync()
                    self.reply(200, {"ok": ok, "log": log, "board": as_json()})
                else:
                    self.reply(404, {"error": "沒有這個位置"})
            except (ValueError, KeyError) as e:
                self.reply(200, {"error": str(e), "board": as_json()})

    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit(f"{port}～{port + 19} 都被佔用了，用 --port 指定別的")
    url = f"http://127.0.0.1:{p}/"
    print(f"看板：{url}（只有這台電腦連得到；Ctrl+C 結束）", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("已結束。")


def main(args):
    args = list(args)
    cmd = args.pop(0) if args else "show"
    if cmd == "show":
        show(0 if flag(args, "--all") else 5)
    elif cmd == "--all":
        show(0)
    elif cmd == "add":
        lane, top = option(args, "--to", DEFAULT_LANE), flag(args, "--top")
        if len(args) != 2:
            sys.exit('用法：ws.py board add <專案代號|-> "內容" [--to 欄] [--top]')
        pid, text = args
        known = projects()
        if pid != "-" and pid not in known:
            sys.exit(f"workspace.json 沒有專案 {pid}；有的專案：{'、'.join(known)}；不屬於任何專案用 -")
        try:
            apply({"op": "add", "lane": lane, "text": (f"[{pid}] " if pid != "-" else "") + text, "top": top})
        except ValueError as e:
            sys.exit(str(e))
        show()
    elif cmd == "move":
        top = flag(args, "--top")
        if len(args) != 2:
            sys.exit("用法：ws.py board move <編號> <欄> [--top]")
        lane, text = card_by_number(args[0])
        try:
            apply({"op": "move", "lane": lane, "text": text, "to": args[1], "top": top})
        except ValueError as e:
            sys.exit(str(e))
        show()
    elif cmd == "rm":
        if len(args) != 1:
            sys.exit("用法：ws.py board rm <編號>")
        lane, text = card_by_number(args[0])
        apply({"op": "rm", "lane": lane, "text": text})
        print(f"已刪除：{text}")
        show()
    elif cmd == "open":
        port = int(option(args, "--port", "8765"))
        serve(port, not flag(args, "--no-browser"))
    elif cmd == "sync":
        ok, log = sync()
        print("\n".join(l for l in log if l))
        sys.exit(0 if ok else 1)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
