# 預設的列印樣式表（CTB）

所有繪圖專案用 CADCraft 出圖時，預設用這一張列印樣式表（CTB，色彩相依）。專案的 PROJECT 另有指定時照 PROJECT。

框架附的是一張**範例表** `default.ctb`：255 個色號全部印成黑色、線寬用物件本身的線寬。請換成自己事務所的 CTB（見「換成自己的表」）。範例表在這個公開版本沒有用 CADCraft 實際出過圖。

## 這個資料夾有什麼

| 檔案 | 內容 |
|---|---|
| [default.cadcraft.json](default.cadcraft.json) | CADCraft 用的表（表名寫在檔案的 `name`）。由腳本從 AutoCAD 的 CTB 轉換產生，不手改 |

## 換成自己的表

```bash
python scripts/plot_styles.py convert <自己的.ctb> docs/harness/modes/drawing/plot-styles/default.cadcraft.json --name <表名.ctb>
python scripts/plot_styles.py list          # 確認內容（只列出不是「黑色、線寬 0」的色號）
```

轉換只處理色彩相依（.ctb）的表；遇到 CADCraft 格式表達不了的設定（淡化、指定線型、端點／接合／填滿樣式）會報錯停下。來源的 CTB 放在專案的 `raw/` 或自己的資料夾。

## 怎麼用

CADCraft 不會自動從任何資料夾載入表，每次 `cadcraft-cli run`（或 MCP 工作階段）都要先載入，再在 `pagesetup` 指定。表會跟著 DWG 存檔，之後重開那張圖就不用再載入。

```python
import plot_styles as ps      # scripts/ 要在 sys.path
cmds = [cc.cmd(c, **p) for c, p in ps.commands()]                    # 放在同一次 run 的開頭
cmds += sheet(..., plot_style=ps.default_name())                     # 技能 ops-001 的 cadcraft_sheet
# 或自己寫：cc.cmd("pagesetup", layout=..., plotStyleTable=ps.default_name(), lineweights=True)
```

指令列直接用：

```bash
python scripts/plot_styles.py commands      # 印出載入指令（stylesmanager load）
```

注意：`pagesetup` 要帶 `lineweights=True`，線寬才會照表印出。

### 全彩物件（和 AutoCAD 的差別）

AutoCAD 用 CTB 出圖時，全彩（RGB）物件保留原本的顏色（例如圖框的彩色標誌）。CADCraft 0.19.0 會把全彩顏色換成最接近的色號再查表，所以可能印成黑色。改 DXF 裡的近似色號（群碼 62）沒有用。

補救（不改 DWG）：

```bash
python scripts/plot_styles.py objcolor <工作資料夾>/default_objcolor.json      # 線寬相同、顏色用物件原色，表名 <原名>_objcolor.ctb
# 同一張圖、同一個版面各出一份：pagesetup 用預設表一份、_objcolor 表一份
python <技能 ops-001>/scripts/pdf_check.py overlay 照表.pdf 物件色.pdf 輸出.pdf --rgb <R,G,B>
```

`overlay` 逐筆對照兩份 PDF 的路徑，只把「在物件色版本是全彩顏色、在正式版被改成別的顏色」的範圍疊回正式版。全彩顏色從 DXF 的 ENTITIES、BLOCKS 段的群碼 420 取（不含視覺樣式等設定物件）。

## 換表之後要驗證

- 載入後用 `stylesmanager save` 取回，255 個樣式和 JSON 相同。
- 指定給版面並存成 DWG，重開後表仍在、版面的 `plotStyleTable` 是這張表。
- 在版面畫幾個代表色號的線，`exportpdf` 後量 PDF 的線寬和顏色和表相符。
