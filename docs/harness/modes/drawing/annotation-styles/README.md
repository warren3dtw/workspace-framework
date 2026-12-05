# 預設的文字與標註樣式

所有繪圖專案出圖時預設用這一套文字樣式和標註樣式。專案的 PROJECT 另有指定時照 PROJECT。

框架附的是一套**範例樣式**（前綴 `STD`，數值取常見的公制製圖設定），讓腳本下載後就能跑。請換成自己事務所的圖面標準：改 [annotation-styles.json](annotation-styles.json)。範例樣式在這個公開版本沒有用 CADCraft 實際套用過，第一次用先跑 `python scripts/cadcraft_smoke.py`。

## 這個資料夾有什麼

| 檔案 | 內容 |
|---|---|
| [annotation-styles.json](annotation-styles.json) | 樣式的定義，尺寸是紙面 mm。要改預設樣式就改這一份 |

套用的腳本是 `scripts/annotation_styles.py`。需要已經建好樣式的範本 DWG 時，用腳本的 `template` 產生。

## 樣式內容（紙面 mm）

樣式名稱是 `<prefix>-<代號>-<N>`，N 是比例分母：`STD-NOTE-50` 是 1:50 的模型空間用的，`STD-NOTE-1` 是圖紙空間（版面）用的。文字樣式的固定字高 = 紙面字高 × N；標註樣式的 DIMSCALE = N。

| 文字樣式 | 字型 | 紙面字高 | 用途 |
|---|---|---|---|
| NOTE | Arial | 2.5 | 一般註解、構件標示、標註文字 |
| NOTE-B | Arial 粗體 | 2.5 | 粗體註解、剖面與細部編號 |
| SUB | Arial 粗體 | 3.5 | 小標題 |
| TITLE | Arial 粗體 | 5 | 視圖標題 |
| TB | Arial 粗體 | 4 | 圖框文字，只在 N=1 建立 |

| 標註樣式 | 和 LIN 的差別 | 用途 |
|---|---|---|
| LIN | — | 線性標註（預設） |
| LIN-OPQ | 文字遮背景（DIMTFILL 1） | 文字壓在線上時 |
| ANG | 後綴 `°` | 角度 |
| RAD | 前綴 `R` | 半徑 |

`NOTE` 和 `LIN` 這兩個代號要保留：腳本的 `--current` 和冒煙測試會用到。完整變數在 JSON；註解圖層（`--layers` 才建立）也定義在 JSON。

## JSON 的欄位

| 欄位 | 內容 |
|---|---|
| `prefix` | 樣式名稱的前綴，例如事務所的縮寫 |
| `字型組` | 每一組把字型代號對到字型檔名；`--fonts` 選用哪一組（預設 `source`，中文圖面用 `zh`） |
| `文字樣式` | `代號`、`字型`（字型組裡的代號）、`紙面字高`、`空間`（`both`，或 `paper` 只在 N=1 建立）、`用途` |
| `標註樣式共同變數` | 每個標註樣式都套用的 DIM 變數（紙面 mm） |
| `標註樣式` | `代號`、`文字樣式`、`變數`（和共同變數不同的部分）、`用途` |
| `圖層` | `名稱`、`color`（色號）、`lineweight`（mm）、`用途` |

## 怎麼用

Windows 上把 `python` 換成 `py`。

```bash
python scripts/annotation_styles.py list                                   # 看定義
python scripts/annotation_styles.py apply <工作圖.dwg> <新檔.dwg> --scale 1 50 --layers   # 套進一張圖，另存新檔
python scripts/annotation_styles.py apply <工作圖.dwg> <新檔.dwg> --scale 1 50 --fonts zh  # 中文圖面：改用微軟正黑體
python scripts/annotation_styles.py commands --scale 50                    # 只印指令，自己併進別的 run
python scripts/annotation_styles.py template <新檔.dwg> --scale 1 50 100   # 從空白公制圖建立只有樣式的範本
```

在專案腳本裡和其他指令放在同一次 `run`：

```python
import annotation_styles as st      # scripts/ 要在 sys.path
import cadcraft_tool as cc
cmds = [cc.cmd(c, **p) for c, p in st.commands([1, 50], fonts="zh")]
cmds += [cc.cmd("dimstyle.current", name=st.name("LIN", 50)),
         cc.cmd("mtext", at=[0, 0], text="樓板", **st.text("NOTE", 50)),
         cc.cmd("dimlinear", p1=[0, 0], p2=[600, 0], at=[300, 200])]
cc.run(工作圖, cmds, save=新檔)
```

要記得的三件事：

1. **畫文字一定要帶字高**：用 `st.text(代號, N)` 取 `style` 和 `height`。cadcraft 的 `mtext` 不會採用樣式的固定字高，不帶就用 TEXTSIZE（cadcraft-cli 0.17.1 實測）。
2. **目前樣式不會留到下一次 run**：樣式存在圖裡會留下來，但每次 `cadcraft-cli run` 都是新的工作階段，畫標註的那一次要先 `dimstyle.current`。
3. **字型**：字型檔要裝在電腦上，沒有時 CADCraft 會用替代字型。同一字高，正黑體比 Arial 寬；換字型後一定要跑 DRAWING 的文字碰撞檢查。

腳本做完會重開存好的圖，逐一比對每個樣式的字型、字高和標註變數，印出 `verified` 和 SHA256。

## 更新

改 `annotation-styles.json`（版本號加一）。從既有圖面提取樣式時，來源的備份放在專案的 `work/<專案>/`，不放這裡。
