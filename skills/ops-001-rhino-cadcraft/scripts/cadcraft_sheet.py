#!/usr/bin/env python3
"""CADCraft 排版用的共用函式：標籤和引線、尺寸鏈、圖框和視埠、試出圖、合併 PDF。

和 cadcraft_tool.py 放在一起用（專案腳本開頭把這個資料夾加進 sys.path）：

    import cadcraft_tool as cc
    import cadcraft_sheet as cs

這裡處理掉 cadcraft-cli 0.17.1 實測到的問題：
- `text` 指令不採用文字樣式的固定字高，沒給 height 就是很小的預設值：這裡的文字一律帶字高。
- `dimlinear` 的 at 和兩個量測點在同一條線上時會量到 0：dim_chain 會先檢查。
- 指令不回傳文字的範圍：用字型檔量字寬（有 Pillow 時），引線才不會壓到字；沒有 Pillow 用估計值。
- 一欄標籤的引線互相交叉：label_column 會調整順序。
- 視埠看到隔壁的視圖、或內容超出視埠：viewport_for 依內容範圍算中心並檢查放不放得下。
- `plot` 一次只出一個版面：preview 逐張出圖並轉成 PNG，plot_merged 合併成一份 PDF（要 PyMuPDF）。

只有 preview 和 plot_merged 需要 PyMuPDF，字寬量測需要 Pillow；其餘只用標準庫。
"""
import os
from pathlib import Path

import cadcraft_tool as cc

FONT_DIRS = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
_font_cache = {}


# ---------------------------------------------------------------- 文字寬度

def _estimate(text, height):
    return sum(1.4 if ord(ch) > 255 else 0.8 for ch in text) * height


def text_width(text, height, font=None):
    """文字在圖上的寬度。height 是 CAD 的字高（大寫字母的高度）。font 是字型檔名，例如 msjh.ttc。"""
    if not font:
        return _estimate(text, height)
    try:
        from PIL import ImageFont
    except ImportError:
        return _estimate(text, height)
    if font not in _font_cache:
        path = next((os.path.join(d, font) for d in FONT_DIRS if os.path.isfile(os.path.join(d, font))), None)
        try:
            f = ImageFont.truetype(path, 1000) if path else None
        except OSError:
            f = None
        if f is not None:
            box = f.getbbox("H")
            _font_cache[font] = (f, float(box[3] - box[1]))       # 字型大小 1000 時大寫 H 的高度
        else:
            _font_cache[font] = None
    entry = _font_cache[font]
    if entry is None or entry[1] <= 0:
        return _estimate(text, height)
    f, cap = entry
    return f.getlength(text) * height / cap


# ---------------------------------------------------------------- 標籤和引線

def _ccw(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def crosses(p1, p2, p3, p4):
    """線段 p1-p2 和 p3-p4 有沒有交叉（端點相接不算）。"""
    d1, d2, d3, d4 = _ccw(p3, p4, p1), _ccw(p3, p4, p2), _ccw(p1, p2, p3), _ccw(p1, p2, p4)
    return (d1 * d2 < 0) and (d3 * d4 < 0)


def label(text, at, target, height, font=None, side="left", layer=None):
    """一段文字加一條引線。at 是文字的左下角；side 是文字在目標的哪一邊：
    "left" 時引線從文字右端出發，"right" 時從文字左端出發。
    （mleader 在 cadcraft-cli 0.17 的 PDF 看不到文字，所以用線加文字。）"""
    out = [cc.cmd("layer.current", name=layer)] if layer else []
    out += [cc.cmd("text", at=[at[0], at[1]], text=text, height=height),
            cc.cmd("line", points=[leader_start(text, at, height, font, side), [target[0], target[1]]])]
    return out


def leader_start(text, at, height, font=None, side="left"):
    gap = 0.6 * height
    x = at[0] + text_width(text, height, font) + gap if side == "left" else at[0] - gap
    return [x, at[1] + 0.45 * height]


def order_column(items, x, y_top, pitch, height, font=None, side="left"):
    """一欄標籤從上到下的順序，讓引線不交叉。items 是 [(文字, 目標點)]，回傳排好的 [(文字, at, 目標點)]。

    先照目標點的高度排，再兩兩對調到沒有交叉為止（對調次數有上限，排不開就維持最後的結果）。"""
    order = sorted(items, key=lambda it: -it[1][1])

    def place(seq):
        return [(t, [x, y_top - i * pitch], tgt) for i, (t, tgt) in enumerate(seq)]

    def crossings(seq):
        placed = place(seq)
        segs = [(leader_start(t, at, height, font, side), tgt) for t, at, tgt in placed]
        return sum(1 for i in range(len(segs)) for j in range(i + 1, len(segs)) if crosses(segs[i][0], segs[i][1], segs[j][0], segs[j][1]))

    best = crossings(order)
    for _ in range(len(order) * len(order) * 4):
        if best == 0:
            break
        improved = False
        for i in range(len(order)):
            for j in range(i + 1, len(order)):
                trial = list(order)
                trial[i], trial[j] = trial[j], trial[i]
                c = crossings(trial)
                if c < best:
                    order, best, improved = trial, c, True
        if not improved:
            break
    return place(order)


def label_column(items, x, y_top, pitch, height, font=None, side="left", layer=None):
    out = []
    for text, at, target in order_column(items, x, y_top, pitch, height, font, side):
        out += label(text, at, target, height, font, side, layer)
    return out


# ---------------------------------------------------------------- 尺寸

def dim_chain(points, at_x=None, at_y=None):
    """連續的線性尺寸。水平尺寸給 at_y（尺寸線的 y），垂直尺寸給 at_x（尺寸線的 x）。"""
    if (at_x is None) == (at_y is None):
        raise ValueError("at_x 和 at_y 只給一個")
    out = []
    for a, b in zip(points, points[1:]):
        if at_y is not None:
            if abs(a[0] - b[0]) < 1e-9:
                raise ValueError("水平尺寸的兩點 x 相同，量到的會是 0：%s %s" % (a, b))
            at = [(a[0] + b[0]) / 2.0, at_y]
        else:
            if abs(a[1] - b[1]) < 1e-9:
                raise ValueError("垂直尺寸的兩點 y 相同，量到的會是 0：%s %s" % (a, b))
            if abs(at_x - a[0]) < 1e-9 and abs(at_x - b[0]) < 1e-9:
                raise ValueError("垂直尺寸的 at_x 和量測點同一個 x，dimlinear 會量成水平距離 0：%s" % at_x)
            at = [at_x, (a[1] + b[1]) / 2.0]
        out.append(cc.cmd("dimlinear", p1=[a[0], a[1]], p2=[b[0], b[1]], at=at))
    return out


# ---------------------------------------------------------------- 版面

PAPER = {"A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0), "A0": (1189.0, 841.0)}


def viewport_for(content, scale, paper_rect, margin=5.0):
    """依內容範圍算視埠。content 是模型空間的 [x0, y0, x1, y1]（含尺寸和標籤），scale 是比例分母，
    paper_rect 是紙面上可以用的範圍 [x0, y0, x1, y1]（mm）。回傳 {"p1", "p2", "center"}；放不下就報錯。"""
    w, h = (content[2] - content[0]) / scale, (content[3] - content[1]) / scale
    pw, ph = paper_rect[2] - paper_rect[0], paper_rect[3] - paper_rect[1]
    if w + 2 * margin > pw or h + 2 * margin > ph:
        raise ValueError("1:%s 放不下：內容 %.0f×%.0f mm，可用 %.0f×%.0f mm（含邊距 %.0f）" % (scale, w, h, pw, ph, margin))
    return {"p1": [paper_rect[0], paper_rect[1]], "p2": [paper_rect[2], paper_rect[3]],
            "center": [(content[0] + content[2]) / 2.0, (content[1] + content[3]) / 2.0]}


def sheet(name, title, project, note, viewports, paper="A3", plot_style="monochrome.ctb",
          layer="0", viewport_layer="0", date="", heights=(4.2333, 3.5, 2.5), styles=None):
    """一張橫式圖紙：圖框、標題欄、視埠。viewports 是 [{"rect": 紙面範圍, "scale": 分母, "content": 模型範圍, "caption": 圖名}]。
    styles 是（標題、圖名、附註）三個文字樣式的名稱，決定字型；不給就用目前的文字樣式。字高一律由 heights 指定。
    回傳指令清單；同一張圖的指令要在同一次 run 送出（視埠用 {last} 接前一個指令的 handle）。"""
    use = lambda i: [cc.cmd("style.current", name=styles[i])] if styles else []
    pw, ph = PAPER[paper]
    h_title, h_sub, h_note = heights
    scales = "、".join("1:%s" % v["scale"] for v in viewports)
    a = [cc.cmd("layout.new", name=name, viewport=False), cc.cmd("layout.set", name=name),
         cc.cmd("pagesetup", layout=name, device="CADCraft PDF", width=pw, height=ph, landscape=True,
                margins=[0, 0, 0, 0], plotArea="layout", scale=1, plotStyleTable=plot_style, lineweights=True),
         cc.cmd("layer.current", name=layer),
         cc.cmd("rectang", p1=[10, 10], p2=[pw - 10, ph - 10]),
         cc.cmd("line", points=[[10, 30], [pw - 10, 30]]),
         cc.cmd("line", points=[[pw - 170, 10], [pw - 170, 30]]), cc.cmd("line", points=[[pw - 70, 10], [pw - 70, 30]]),
         ] + use(0) + [
         cc.cmd("text", at=[15, 17], text=project, height=h_title),
         cc.cmd("text", at=[pw - 165, 17], text=title, height=h_title),
         cc.cmd("text", at=[pw - 65, 17], text=name, height=h_title),
         ] + use(2) + [
         cc.cmd("text", at=[15, 33], text=note, height=h_note),
         cc.cmd("text", at=[pw - 170, 33], text=("比例 %s／%s　%s" % (scales, paper, date)).strip(), height=h_note)]
    for v in viewports:
        r = v["rect"]
        vp = viewport_for(v["content"], v["scale"], [r[0], r[1] + 8, r[2], r[3]], v.get("margin", 5.0))
        a += [cc.cmd("layer.current", name=layer)] + use(1) + [
              cc.cmd("text", at=[r[0] + 2, r[1] + 1], text="%s　1:%s" % (v["caption"], v["scale"]), height=h_sub),
              cc.cmd("layer.current", name=viewport_layer),
              cc.cmd("mview", p1=vp["p1"], p2=vp["p2"], layout=name),
              cc.cmd("viewport.set", handle="{last}", scale="1:%s" % v["scale"], center=vp["center"], locked=True)]
    return a


# ---------------------------------------------------------------- 出圖

def _fitz():
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        try:
            import fitz
            return fitz
        except ImportError:
            raise cc.CadcraftError("這一步需要 PyMuPDF：py -m pip install pymupdf")


def preview(dwg, layouts, outdir, dpi=110):
    """每個版面試出一份 PDF 並轉成 PNG，放在 outdir（工作資料夾，不是 output/）。回傳每張的頁面尺寸和文字數。"""
    fitz = _fitz()
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    report = []
    for name in layouts:
        one = outdir / (name + "_preview.pdf")
        if one.exists():
            one.unlink()
        cc.run(dwg, [cc.cmd("plot", path=str(one), layout=name, device="CADCraft PDF")])
        doc = fitz.open(str(one))
        page = doc[0]
        png = outdir / (name + ".png")
        page.get_pixmap(dpi=dpi).save(str(png))
        report.append({"layout": name, "png": str(png), "width_mm": round(page.rect.width / 72 * 25.4, 1),
                       "height_mm": round(page.rect.height / 72 * 25.4, 1), "words": len(page.get_text("words"))})
        doc.close()
    return report


def plot_merged(dwg, layouts, pdf, tmpdir):
    """逐張正式出圖，合併成一份 PDF。pdf 已存在就報錯（交付不覆寫）。回傳頁數和 SHA256。"""
    fitz = _fitz()
    pdf, tmpdir = Path(pdf), Path(tmpdir)
    cc.check_write(str(pdf))
    if pdf.exists():
        raise cc.CadcraftError("已存在，用新的版本號：%s" % pdf)
    pdf.parent.mkdir(parents=True, exist_ok=True)
    tmpdir.mkdir(parents=True, exist_ok=True)
    merged = fitz.open()
    for name in layouts:
        one = tmpdir / (name + "_plot.pdf")
        if one.exists():
            one.unlink()
        cc.run(dwg, [cc.cmd("plot", path=str(one), layout=name, device="CADCraft PDF")])
        d = fitz.open(str(one))
        merged.insert_pdf(d)
        d.close()
    pages = merged.page_count
    merged.save(str(pdf))
    merged.close()
    return {"pdf": str(pdf), "pages": pages, "sha256": cc.sha256(str(pdf))}
