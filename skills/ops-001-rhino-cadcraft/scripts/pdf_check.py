#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""出圖 PDF 的兩個檢查與補救，需要 PyMuPDF（py -m pip install pymupdf）。

1. text_clashes：文字被線穿過、文字疊到文字（含超出圖號圈、標題欄換行疊字）。製圖不允許，出圖後必查。
   做法：每段文字取字身範圍（基線往上 0.78、往下 0.08 個字級，沿文字方向取實際字元範圍，四周再內縮一點），
   查有沒有線段穿進去、和別段文字的字身有沒有重疊。只碰到邊不算（引線接到文字尾、底線不算）。
2. truecolor_overlay：CADCraft 0.19.0 用色彩相依 CTB 出圖時，全彩（RGB）物件會先換成最接近的色號再查表，
   所以照表出圖會把彩色標誌印成黑色；AutoCAD 則保留全彩物件的顏色。補救：同一頁再出一份「線寬照表、
   顏色用物件原色」的 PDF，把全彩物件被改色的範圍疊回正式 PDF。

用法：
    python pdf_check.py clash <檔.pdf> [--page 0]
    python pdf_check.py overlay <照表.pdf> <物件色.pdf> <輸出.pdf> --rgb 240,84,34 --rgb 254,254,254
"""
import argparse
import json
import sys


def _fitz():
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        import fitz
        return fitz


# ---------------------------------------------------------------- 文字碰撞

def _bodies(page, fz):
    out = []
    for b in page.get_text("rawdict")["blocks"]:
        for l in b.get("lines", []):
            dx, dy = l["dir"]
            for s in l["spans"]:
                chars = [c for c in s["chars"] if c["c"].strip()]
                if not chars:
                    continue
                size = s["size"]
                ox, oy = s["origin"]
                ux, uy = dy, -dx                      # 字的「上」方向（PDF 的 y 向下）
                across = [(ox + ux * k * size, oy + uy * k * size) for k in (-0.08, 0.78)]
                if abs(dx) >= abs(dy):                # 橫書：x 取字元範圍，y 取字身
                    r = fz.Rect(min(c["bbox"][0] for c in chars), min(p[1] for p in across),
                                max(c["bbox"][2] for c in chars), max(p[1] for p in across))
                else:                                 # 直書：y 取字元範圍，x 取字身
                    r = fz.Rect(min(p[0] for p in across), min(c["bbox"][1] for c in chars),
                                max(p[0] for p in across), max(c["bbox"][3] for c in chars))
                out.append({"text": "".join(c["c"] for c in s["chars"]).strip(), "rect": r})
    return out


def _segments(page, fz):
    segs = []
    for d in page.get_drawings():
        c = d.get("color")
        # 只看看得到的線：只有填色的路徑（例如標註文字後面的白色遮罩）和白色的線不算
        if "s" not in (d.get("type") or "") or c is None or min(c) >= 0.98:
            continue
        for it in d["items"]:
            if it[0] == "l":
                segs.append((it[1], it[2]))
            elif it[0] == "c":
                p0, c1, c2, p3 = it[1:5]
                prev = p0
                for k in range(1, 9):
                    t = k / 8.0
                    pt = (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t * t * c2 + t ** 3 * p3
                    segs.append((prev, pt))
                    prev = pt
            elif it[0] == "re":
                r = it[1]
                pts = [r.tl, r.tr, r.br, r.bl, r.tl]
                segs += list(zip(pts, pts[1:]))
            elif it[0] == "qu":
                q = it[1]
                pts = [q.ul, q.ur, q.lr, q.ll, q.ul]
                segs += list(zip(pts, pts[1:]))
    return segs


def _hits(p, q, r):
    """線段 p-q 是否穿進矩形 r 的內部（Liang-Barsky）。"""
    dx, dy = q.x - p.x, q.y - p.y
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p.x - r.x0), (dx, r.x1 - p.x), (-dy, p.y - r.y0), (dy, r.y1 - p.y)):
        if pp == 0:
            if qq <= 0:
                return False
        else:
            t = qq / pp
            if pp < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 >= t1:
                return False
    return t1 - t0 > 1e-6


def text_clashes(pdf, page_no=0, shrink=0.12, text_shrink=0.02, min_overlap=0.3):
    """回傳 [{type: line|text, text, other?, rect}]；空清單表示沒有碰撞。"""
    fz = _fitz()
    with fz.open(pdf) as doc:
        page = doc[page_no]
        bodies = _bodies(page, fz)
        segs = _segments(page, fz)
    inner, tight = [], []
    for b in bodies:
        r = b["rect"]
        m = shrink * min(r.width, r.height)
        inner.append(fz.Rect(r.x0 + m, r.y0 + m, r.x1 - m, r.y1 - m))     # 線穿過：內縮，碰到邊不算
        m = text_shrink * min(r.width, r.height)
        tight.append(fz.Rect(r.x0 + m, r.y0 + m, r.x1 - m, r.y1 - m))     # 疊字：字身本身就是字形範圍
    issues = []
    for i, b in enumerate(bodies):
        n = sum(1 for p, q in segs if _hits(p, q, inner[i]))
        if n:
            issues.append({"type": "line", "text": b["text"], "segments": n, "rect": [round(v, 1) for v in b["rect"]]})
        for j in range(i + 1, len(bodies)):
            x = fz.Rect(tight[i]) & tight[j]
            if not x.is_empty and x.width > min_overlap and x.height > min_overlap:
                issues.append({"type": "text", "text": b["text"], "other": bodies[j]["text"],
                               "rect": [round(v, 1) for v in b["rect"]]})
    return issues


# ---------------------------------------------------------------- 全彩物件疊印

def _near(c, rgb, tol=2):
    return bool(c) and all(abs(c[k] * 255 - rgb[k]) <= tol for k in range(3))


def truecolor_overlay(pdf_ctb, pdf_obj, out, rgbs, page_no=0, pad=1.0):
    """pdf_ctb：照 CTB 出的正式頁；pdf_obj：同一頁、線寬照表但顏色用物件原色（例如 default_objcolor.ctb）。
    兩份的路徑逐筆對照：在物件色版本是全彩顏色（rgbs）、在正式版被改成別的顏色的路徑，取範圍合併後，
    把物件色版本的那一塊疊回正式版。回傳疊回的範圍。兩份路徑數不同就報錯（不是同一張圖同一個版面）。"""
    fz = _fitz()
    rgbs = [tuple(v) for v in rgbs if tuple(v) != (0, 0, 0)]
    with fz.open(pdf_ctb) as a, fz.open(pdf_obj) as b:
        da, db = a[page_no].get_drawings(), b[page_no].get_drawings()
        if len(da) != len(db):
            raise ValueError("兩份 PDF 的路徑數不同（%d、%d），不是同一頁的兩種出圖" % (len(da), len(db)))
        rects = []
        for x, y in zip(da, db):
            for k in ("fill", "color"):
                c = y.get(k)
                if c and any(_near(c, rgb) for rgb in rgbs) and not _near(x.get(k), tuple(v * 255 for v in c)):
                    rects.append(fz.Rect(y["rect"]) + (-pad, -pad, pad, pad))
                    break
        regions = []
        for r in rects:
            regions.append(r)
            merged = True
            while merged:
                merged = False
                for i in range(len(regions) - 1):
                    if regions[i].intersects(regions[-1]):
                        regions[i] |= regions.pop()
                        merged = True
                        break
        doc = fz.open()
        doc.insert_pdf(a)
        pg = doc[page_no]
        for r in regions:
            pg.draw_rect(r, color=None, fill=(1, 1, 1), overlay=True)
            pg.show_pdf_page(r, b, page_no, clip=r, overlay=True)
        doc.save(out, garbage=3, deflate=True)
    return [[round(v, 2) for v in r] for r in regions]


def main(argv=None):
    ap = argparse.ArgumentParser(description="出圖 PDF 的檢查與補救")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clash", help="文字壓線、文字疊字")
    c.add_argument("pdf")
    c.add_argument("--page", type=int, default=0)
    o = sub.add_parser("overlay", help="全彩物件保留顏色")
    o.add_argument("pdf_ctb")
    o.add_argument("pdf_obj")
    o.add_argument("out")
    o.add_argument("--rgb", action="append", required=True, help="r,g,b，可重複")
    o.add_argument("--page", type=int, default=0)
    a = ap.parse_args(argv)
    if a.cmd == "clash":
        iss = text_clashes(a.pdf, a.page)
        print(json.dumps({"issues": len(iss), "items": iss}, ensure_ascii=False, indent=1))
        sys.exit(1 if iss else 0)
    rgbs = [tuple(int(v) for v in s.split(",")) for s in a.rgb]
    print(json.dumps({"regions": truecolor_overlay(a.pdf_ctb, a.pdf_obj, a.out, rgbs, a.page)}))


if __name__ == "__main__":
    main()
