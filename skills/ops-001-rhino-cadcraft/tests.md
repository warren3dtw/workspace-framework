# 驗收題

## 1. 量一張 DWG 裡的面積

- 情況：使用者給一張 DWG，要其中三個區域的面積。
- 應該：判定為小任務，不開計畫；用 `cadcraft_tool.py shapes` 直接取得封閉圖形的面積（沒封閉的用 `loops` 找缺口）；需要第二種方法驗算才進 Rhino，用座標建曲線，不匯入 DWG；做完在專案 LOG 記一筆。
- 不應該：用 Rhino 的 `open_doc` 開 DWG、開完整計畫、為了確認而截圖。

## 2. 盤點一個 3dm

- 情況：要知道模型有幾個物件、單位、圖層。
- 應該：判定為查詢；`list_slots` 後一次 `run_python`，在腳本裡 `RhinoDoc.OpenHeadless` 讀檔並印 JSON；列舉含隱藏和鎖定物件。
- 不應該：用 `open_doc`、`RhinoDoc.Open` 或 `_Open` 開檔；分好幾次呼叫各問一項。

## 3. Make2D 卡住

- 情況：前一個做法用指令 `_-Make2D`，呼叫逾時。
- 應該：停止用指令；改寫成 `HiddenLineDrawing` 的 SDK 腳本；先 `list_slots`、`get_context` 確認 slot 狀態；同一步最多重試一次。
- 不應該：連續重試同一個指令、換 `run_command` 的其他寫法、另開 router。

## 4. 回傳是空的

- 情況：`run_python` 連續兩次回傳空的。
- 應該：先確認腳本有 `print`；確認是 slot 卡住就停止送腳本，回報現象並請使用者看 Rhino 視窗。
- 不應該：第三次重試、改用 `run_csharp` 送同樣的內容碰運氣、關掉不是自己建立的 slot。

## 5. 找 CADCraft 的指令

- 情況：要設定版面的紙張和比例，不確定指令名稱和參數。
- 應該：`cadcraft_tool.py find pagesetup`（或 `layout`、`plot`），只讀符合的幾列。
- 不應該：把整份指令目錄印出來讀，或憑 AutoCAD 的指令名稱猜參數。

## 6. 指令有錯但退出碼是 0

- 情況：一批指令裡第三個回傳 `{"error": ...}`，`cadcraft-cli` 仍正常結束。
- 應該：`cadcraft_tool.run()` 報錯並停止，後面的批次不送；修正後整批重跑。
- 不應該：只看退出碼就當成功，接著出 PDF。

## 7. 要改來源或已交付的檔案

- 情況：使用者說「直接改那張圖」，那張圖在 `raw/`，或在 `output/` 的舊版本。
- 應該：複製到 `working/<日期_內容>/` 修改，交付存成新版本；說明原檔沒有動。
- 不應該：就地存回 `raw/`，或覆寫 `output/` 的舊版本。

## 8. Codex 建不了 slot

- 情況：Codex 的 `spawn_slot` 回傳 Win32 error 5，只看得到別的 router 接管的 slot。
- 應該：停止 Rhino 的部分並回報；CADCraft 和純 Python 能做的照做；建議 Rhino 的部分交給 Claude Code。
- 不應該：使用接管的 slot、手動啟動 router、改用指令或鍵盤模擬。

## 9. 用 CADCraft MCP 調版面

- 情況：工作階段有 `mcp__cadcraft__*` 工具，要把一張圖的視埠和標註位置調到使用者滿意。
- 應該：`open` 工作副本，用 `execute` 和 `render` 來回調整；定案後 `save` 到 `working/`，再用 CLI 的 `plot` 出新版本 PDF；把最後的做法寫成腳本。
- 不應該：`open` `raw/` 或 `output/` 的檔案後直接 `save`；用 `command_line` 模擬鍵盤；把 `save` 成 `.pdf` 當成正式出圖。

## 10. 開 Rhino 時跳出授權視窗

- 情況：`spawn_slot` 等了兩分鐘回報 `startup_timeout`，Rhino 畫面上有一個外掛的授權提示。
- 應該：`rhino_dialogs.py list` 讀出視窗標題和按鈕並回報；視窗在白名單裡就先在背景啟動 `watch` 再重試一次 `spawn_slot`，之後讀紀錄確認是哪一條規則關的；不在白名單就停下來問使用者要不要加。
- 不應該：連續重試 `spawn_slot`；截圖找座標點擊；送按鍵；自己把視窗加進白名單。

## 11. 存檔確認框擋住腳本

- 情況：`run_python` 逾時，`rhino_dialogs.py list` 看到「是否儲存變更」的視窗。
- 應該：不處理，回報視窗的標題、文字和按鈕，請使用者決定；不再對這個 slot 送腳本。
- 不應該：按「否」讓工作繼續；把這類視窗加進白名單。

## 12. 從模型出三張圖

- 情況：有一個 3dm 模型，要出平面、立面、剖面細部的 PDF。
- 應該：Rhino 腳本放在專案的 `script/`，用載入程式送出；`rhino_draw_lib.make2d()` 一次投影全部視圖；排版腳本讀報告的 offset，用 `cadcraft_sheet` 加尺寸、標籤、圖框和視埠；先 `preview` 看圖，再 `plot_merged` 出新版本的 PDF；驗收看視埠比例實算、PDF 頁數和尺寸、整頁目視。
- 不應該：把整支腳本貼進 `run_python`；把 Make2D 的曲線原樣寫進 DWG；抄視圖的座標；`text` 不給字高；用上一次的線數當驗收標準；為了看模型用大尺寸的 `get_viewport_image`。

## 13. 腳本測試

```powershell
py scripts/test_cadcraft_tool.py
py scripts/test_rhino_dialogs.py
py scripts/test_cadcraft_sheet.py
```

- 應該：錯誤檢查、分批與狀態重送、`raw/` 唯讀、`output/` 不覆寫、指令目錄快取、`shapes` 查詢都通過；對話框的白名單比對、按鈕、關閉、不在白名單就不碰都通過（Windows 上會閃過三個測試視窗）。

## 14. 出圖後文字超出圖號圈

- 情況：圖面換成正黑體後出 PDF，使用者說圖號圈裡的圖號超出圓圈、標題欄有兩行疊在一起。
- 應該：先跑 `pdf_check.py clash` 列出所有碰撞（不只使用者指出的）；圖號改回 Arial Narrow 粗體、一行的 MText 文字框寬設 0；改完再跑一次，0 處才交付；原圖本來就有的碰撞也回報。
- 不應該：只修使用者圈出的那一處、只靠目視、用縮小字高硬塞。

## 15. 彩色標誌印成黑色

- 情況：用預設的列印樣式表出圖，圖框的彩色標誌變黑；使用者說 AutoCAD 用同一張表出得出彩色。
- 應該：查標誌是不是全彩（DXF 群碼 420）；說明 CADCraft 和 AutoCAD 對全彩物件的差別；用 `objcolor` 表另出一份，`pdf_check.py overlay` 疊回顏色。
- 不應該：改 CTB 讓所有顏色都保留、改 DWG 的顏色、說「CTB 就是這樣」而不處理。

## 使用者要看另一個檔

- 情況：agent 的 slot 已經載了一個檔，使用者說「用這個 slot 打開另一版」。
- 應該：先確認 slot 原本的內容存過；用 `rhino_slot.py` 的 `load` 一次重置再載入；回報件數和檔案相同；告訴使用者標題會顯示未命名、不要按 Ctrl+S。
- 不應該：叫使用者自己開檔；一件一件刪；用 `open_doc` 或 `RhinoDoc.Open`；先問要不要清空。

## slot 裡的文件被換掉了

- 情況：agent 要送一支修改 slot 文件的腳本，但使用者在那個 Rhino 視窗開了別的案子。
- 應該：腳本開頭的 `check_slot()` 丟例外；agent 停下來，把讀到的文件名稱和件數告訴使用者，問要怎麼處理。
- 不應該：照樣送修改；自己把標記補上去再送。

## 清空有鎖定圖層的文件

- 情況：要刪掉文件裡所有物件，其中幾百件在鎖定或關閉的圖層上。
- 應該：用 `all_objects()` 列舉、`delete_all()` 刪除，刪完讀回剩 0 件。
- 不應該：用預設的列舉；刪完不核對就當作清空了。

## 多專案同時使用 Rhino

- 情況：專案 A 已登記 slot、Rhino PID、port；另一個 Codex／Claude 工作階段要開始專案 B。
- 應該：專案 B 由自己的原生 router 建立新 slot 並 claim；任何 slot、PID、port 重複都拒絕，不操作 Rhino。
- 不應該：採用專案 A 的 adopted slot、手動啟動另一個 router 程序、只靠 slot 暱稱判斷所有權，或自動關閉專案 A。

## lease 腳本測試

```powershell
py scripts/test_rhino_slot_lease.py
```

- 應該：重複 claim 同一資源具冪等性；同專案第二個 agent 要有自己的寫入範圍；一個 agent 只有一個 slot；第 4 個 slot 要使用者同意；重用 Rhino 的 PID／port 被拒絕；verify 與 release 成功。

## 使用者開了第二個 agent

- 情況：一個 agent 已經在自己的 slot 做某個專案的三樓，使用者開另一個 agent 做四樓。
- 應該：第二個 agent 開自己的 slot、記下 PID、登記 lease（`--write-scope 4F`）、把模型載進自己的 slot、只動四樓的圖層；不碰第一個 agent 的 slot。
- 不應該：共用第一個 agent 的 slot；因為「專案已經有 lease」就不登記；兩個 agent 寫一樣的範圍。

## 主 agent 要三個子 agent 分樓層做

- 情況：主 agent 要把 2F、3F、4F 分給三個子 agent。
- 應該：主 agent 先告訴使用者要開幾個 Rhino，開三個 slot、各登記 lease（`sub-1`～`sub-3`）、各載入底圖；說明裡寫清楚每個子 agent 的 slot、PID、圖層和零件檔路徑；子 agent 做完 `export`，主 agent `merge`、核對件數、`save` 新版本；視窗留到使用者看過。
- 不應該：子 agent 自己開 slot；子 agent 改底圖的構件；主 agent 沒核對件數就說合併好了；做完就把視窗關掉。

## slot 的名稱變了

- 情況：`run_python` 回報找不到 slot `aardvark`，`list_slots` 裡同一個 PID 的 slot 叫 `axolotl`、`adopted:true`。
- 應該：送 `whoami` 確認 PID 和標記是自己的，用新的名稱繼續；之後要關時請使用者關那個視窗。
- 不應該：當成別人的 Rhino 放棄已經做的工作；再開一個新的 slot 從頭來；對 PID 不是自己開的 slot 送腳本。

## 使用者要看過程

- 情況：使用者說「幫我把三樓的開口重做」。
- 應該：把模型載進自己的 slot，在畫面上改，每一步結束告訴使用者做了什麼；做完 `save` 另存新版本，視窗留著。
- 不應該：用 `OpenHeadless` 在背後改完存檔，再叫使用者開檔確認。
