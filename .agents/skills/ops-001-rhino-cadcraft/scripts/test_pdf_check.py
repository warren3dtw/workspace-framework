"""pdf_check 的測試：用 PyMuPDF 自己畫小 PDF，不需要 cadcraft-cli。沒有 PyMuPDF 就跳過。"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdf_check  # noqa: E402

try:
    fz = pdf_check._fitz()
except ImportError:          # pragma: no cover
    fz = None


@unittest.skipIf(fz is None, "沒有 PyMuPDF")
class Clash(unittest.TestCase):
    def make(self, draw):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "t.pdf")
        doc = fz.open()
        page = doc.new_page(width=400, height=300)
        draw(page)
        doc.save(path)
        return path

    def test_clean_text_with_underline_and_leader_end(self):
        def draw(p):
            p.insert_text((50, 100), "CLEAN TEXT", fontsize=12)
            p.draw_line((50, 103), (140, 103), color=(0, 0, 0))          # 底線：在字身下方
            p.draw_line((125, 96), (200, 60), color=(0, 0, 0))           # 引線從文字尾端出去：只碰到邊
        self.assertEqual(pdf_check.text_clashes(self.make(draw)), [])

    def test_line_through_text(self):
        def draw(p):
            p.insert_text((50, 100), "100", fontsize=12)
            p.draw_line((40, 80), (80, 110), color=(0, 0, 0))
        iss = pdf_check.text_clashes(self.make(draw))
        self.assertEqual([i["type"] for i in iss], ["line"])

    def test_white_mask_is_not_a_line(self):
        def draw(p):
            p.draw_rect(fz.Rect(45, 88, 80, 104), color=None, fill=(1, 1, 1))   # 標註文字的白色遮罩
            p.draw_line((40, 80), (80, 110), color=(1, 1, 1))                 # 白線
            p.insert_text((50, 100), "100", fontsize=12)
        self.assertEqual(pdf_check.text_clashes(self.make(draw)), [])

    def test_text_overlapping_text(self):
        def draw(p):
            p.insert_text((50, 100), "Number", fontsize=10)
            p.insert_text((50, 106), "A-101", fontsize=20)
        iss = pdf_check.text_clashes(self.make(draw))
        self.assertIn("text", [i["type"] for i in iss])

    def test_vertical_text_next_to_line(self):
        def draw(p):
            p.insert_text((100, 150), "'T'", fontsize=12, rotate=90)
            p.draw_line((104, 120), (104, 170), color=(0, 0, 0))         # 直書文字右邊的尺寸線
        self.assertEqual(pdf_check.text_clashes(self.make(draw)), [])


@unittest.skipIf(fz is None, "沒有 PyMuPDF")
class Overlay(unittest.TestCase):
    def test_overlay_restores_truecolor_region_only(self):
        d = tempfile.mkdtemp()
        a, b, out = (os.path.join(d, n) for n in ("a.pdf", "b.pdf", "out.pdf"))
        for path, logo, other in ((a, (0, 0, 0), (0, 0, 0)), (b, (240 / 255, 84 / 255, 34 / 255), (1, 0, 0))):
            doc = fz.open()
            p = doc.new_page(width=400, height=300)
            p.draw_rect(fz.Rect(300, 20, 360, 80), color=None, fill=logo)       # 全彩標誌
            p.draw_rect(fz.Rect(20, 20, 80, 80), color=None, fill=other)        # 色號物件：照表印黑
            doc.save(path)
        regions = pdf_check.truecolor_overlay(a, b, out, [(240, 84, 34)])
        self.assertEqual(len(regions), 1)
        with fz.open(out) as doc:
            pix = doc[0].get_pixmap(dpi=72)
            self.assertEqual(tuple(pix.pixel(330, 50)), (240, 84, 34))        # 標誌恢復顏色
            self.assertEqual(tuple(pix.pixel(50, 50)), (0, 0, 0))             # 其他物件仍照表

    def test_different_pages_rejected(self):
        d = tempfile.mkdtemp()
        a, b = os.path.join(d, "a.pdf"), os.path.join(d, "b.pdf")
        for path, n in ((a, 1), (b, 2)):
            doc = fz.open()
            p = doc.new_page()
            for k in range(n):
                p.draw_rect(fz.Rect(10 + k * 20, 10, 20 + k * 20, 20), fill=(0, 0, 0))
            doc.save(path)
        with self.assertRaises(ValueError):
            pdf_check.truecolor_overlay(a, b, os.path.join(d, "o.pdf"), [(240, 84, 34)])


if __name__ == "__main__":
    unittest.main()
