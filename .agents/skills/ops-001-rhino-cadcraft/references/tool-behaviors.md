# 已知的工具行為

技能 `ops-001-rhino-cadcraft` 的參考資料。都是個案實測和文件摘錄，和版本有關，換版本要重新查證；不是通用規範。字高、比例、字型這類數值不放在這裡，讀專案的 PROJECT。

| 工具與版本 | 行為 | 做法 |
|---|---|---|
| cadcraft-cli 0.19.0 | 色彩相依 CTB 出圖時，全彩物件換成最接近的色號再查表（例如橘紅色 → 黑；254,254,254 → 色號 7）；改 DXF 的近似色號（62）沒有用 | 規則 42：`pdf_check.py overlay` |
| cadcraft-cli 0.19.0 | MText 內嵌字型（`\f`）只認得字型檔名；「Microsoft JhengHei」「微軟正黑體」認不得，英數字畫成單線字 | 字型一致的拿掉內嵌字型、改物件的文字樣式；必須保留的寫成檔名（`msjh`、`msjhbd`、`kaiu`），AutoCAD 開啟會替代字型 |
| cadcraft-cli 0.19.0 | 依正黑體算 MText 換行時算寬了：用字型量放得下的「Sheet Number」被換成兩行 | 規則 41：原本一行的文字框寬設 0 |
| cadcraft-cli 0.19.0 | 寫 DXF 時 MText 的 250 字元分段會斷在 `^I`（Tab）中間，讀回後變成「^I」兩個字 | 自己寫 DXF 時重新分段，不斷在 ^ 之後 |
| cadcraft-cli 0.19.0 | 出 PDF 不輸出點陣影像；ACAD_TABLE 的儲存格文字畫不出來；不支援用超大字高空白撐行距的 MText 寫法 | 有這些內容的頁用 AutoCAD 出，或用原版 PDF 頁，先問使用者 |
| cadcraft-cli 0.19.0 | `properties.set` 的 `style`（文字）、`leaders`（多重引線）不報錯也不生效；`matchprop` 的 `text` 連字高一起複製、改不到多重引線 | 規則 43 |
| cadcraft-cli 0.19.0 | 指令代號以 `-` 開頭（`-xref`）用空白接在 `--cmd` 後面會被當成旗標 | 一律寫 `--cmd=-xref {…}`；`cc.cmd()` 已經這樣做 |
| cadcraft-cli 0.19.0 | 對齊尺寸的字向由尺寸線在被量邊的哪一側決定，對調兩點沒有用 | `dimaligned` 之後用 `dimtedit.angle` 指定角度 |
| cadcraft-cli 0.17.0 | `mleader` 在 PDF 只見引線、不見文字，原因未確認 | 改用線加文字；新版本先試一次再決定 |
| cadcraft-cli 0.19.0 | PDF 的中文渲染正確，但文字抽取是亂碼 | 中文用 DWG 內容和渲染目視驗證；數字和圖號才用 PDF 文字解析 |
| cadcraft-cli（文件） | 只用已安裝的 TrueType 字型；替代字型由 `FONTALT`、`FONTFALLBACK` 控制 | 出圖前確認字型；缺字時設替代字型，不換字型名稱硬套 |
| cadcraft-cli（文件） | 另存 DWG 的預設版本偏舊，multileader 在較新的版本才維持單一物件 | `saveas` 明確指定 `version`；存後用 `inspect` 重開確認 |
| cadcraft-cli（文件） | DWG 存檔可能遺失 CADCraft 還沒支援的內容 | 使用者用 AutoCAD 調整過的圖，改之前先比對物件數，改之後再比一次；差異列給使用者 |
| Rhino 8.36 | `HiddenLineDrawing` 可以投影實體；含 block 的模型要先炸開（`InstanceObject.Explode`） | Make2D 用 SDK，不用指令 `_-Make2D` |
| Rhino 8.36（OpenHeadless） | 直接改 `doc.Layers[i].IsVisible` 再 `CommitChanges()`，`WriteFile` 存出的檔案裡圖層仍是開的 | 用 `doc.Layers.Modify(layer, index, True)`；存檔後用 `File3dm.Read` 讀回確認可見性 |
| Rhino 8.36 | 預設的物件列舉不含隱藏物件 | `ObjectEnumeratorSettings.HiddenObjects = True`；`list_objects` 帶 `includeHidden: true` |
| Rhino 8.36 | 預設網格匯出大模型會吃光記憶體 | 匯出時指定較粗的網格參數，先用一小部分試 |
| Rhino 8.35＋VisualARQ 3.10 | VisualARQ 授權過期時，每次啟動都跳出對話框，`spawn_slot` 等 120 秒後回報 `startup_timeout` | 規則 28：`spawn_slot` 前啟動 `rhino_dialogs.py watch`（這個視窗要先經使用者同意加進白名單；視窗的文字跟著 Rhino 的介面語言變，中文版和英文版各要一條）；根本解法是停用外掛或更新授權 |
| Rhino MCP | `run_python` 的回傳會把 Rhino 指令列的訊息（例如「正在建立網格...」）接在腳本輸出前面 | 腳本最後只 `print` 一列 JSON；讀回傳時取最後一列 |
| Rhino MCP | 自己用 `spawn_slot` 建立的 slot（`adopted:false`），幾分鐘後 `list_slots` 變成 `adopted:true`，`close_slot` 回報 `cannot_close_adopted`。原因未確認 | 建立後記下 PID；結束時 `close_slot` 失敗就回報 PID，請使用者關閉，或經使用者同意後結束那個 PID |
| Rhino 8.35 | `doc.Objects.Count` 和實際看得到的物件數不同（實測 2 對 1） | 數量用 `GetObjectList` 加 `ObjectEnumeratorSettings` 或 `list_objects` |
| Rhino MCP | `get_viewport_image` 預設尺寸的回傳約 20 KB 的 base64，並把文件標成已修改；預設鏡頭不會對準物件 | 規則 8；真的要看圖時帶 `boxMin`／`boxMax`，之後不要把「已修改」當成有人改過模型 |
| Grasshopper 工具 | `g1_describe_component`／`g1_place_component` 用名稱時，同名元件不會提示，直接回傳其中一個（`Volume` 回傳的是 Kangaroo2 的） | 先 `g1_search_components` 加 `category` 找到 Guid，放置和查詢都用 Guid |
| Grasshopper 工具 | 沒有改滑桿數值、bake（烘焙成 Rhino 物件）、開啟或儲存 `.gh` 檔的工具；`g1_get_canvas_graph` 的數值是四捨五入的文字（`5.76e+11`） | 用 `run_python` 經 `Grasshopper.Instances.ActiveCanvas.Document` 改滑桿（`SetSliderValue`）、讀 `VolatileData` 的精確值 |
| Grasshopper | `Center Box` 的 X、Y、Z 是半邊長：輸入 6000 得到 12000 的箱體 | 元件說明不夠時，用已知答案的小例子核對數值再往下做 |
| Rhino 8.35 | `HiddenLineDrawing` 回傳的線段是 NURBS 曲線，直接寫進 DWG 會變成 SPLINE（CADCraft 讀到 570 個 Spline、0 個 Line） | 直線先換成 `LineCurve` 再寫；`rhino_draw_lib.make2d()` 已經這樣做 |
| Rhino 8.35 | 預設填充圖樣 `Hatch1` 在倍率 1 時線距是 0.125；mm 的圖直接用小倍率會印成一片灰 | 用線距指定：`rhino_draw_lib.hatch_scale()`；1:5 的圖線距約 12.5 mm（紙面 2.5 mm） |
| Rhino 8.35 | Rhino 的 Hatch 物件寫進 DWG 後，CADCraft 0.17.1 讀得到也印得出來 | 剖面填充可以在 Rhino 這一步做，不必到 CADCraft 再選邊界 |
| cadcraft-cli 0.17.1 | `text` 不採用目前文字樣式的固定字高；沒給 `height` 時字高大約 0.26，印出來看不見 | 每一段文字都帶 `height`；`cadcraft_sheet` 的函式都會帶 |
| cadcraft-cli 0.17.1 | `dimlinear` 的 `at` 和兩個量測點在同一條垂直線上時，量到的是水平距離 0 | `at` 要離開量測點的連線；`cadcraft_sheet.dim_chain()` 會先檢查 |
| cadcraft-cli 0.17.1 | 指令不回傳文字的範圍，引線的起點只能自己算 | `cadcraft_sheet.text_width()` 用字型檔量（要 Pillow） |
| cadcraft-cli 0.17.1 | `plot` 一次出一個版面；`mview` 之後的 `viewport.set` 用 `{last}` 接 handle，兩個指令被分到不同批次就接不上 | 一張圖紙的指令放同一次 `run`；多頁 PDF 用 `cadcraft_sheet.plot_merged()`（要 PyMuPDF） |
| cadcraft-cli 0.17.1 | PDF 的中文可以抽取成文字（0.19.0 記的是亂碼） | 每個版本自己試一次，不沿用別的版本的結論 |
| Rhino MCP 0.4.0 | 多個 router 同時執行時，後啟動的 router 可能看不到 slot 或接管別人的 slot | 一個專案一個 slot，每次呼叫帶 slot；見技能的第十二節 slot lease |
| Rhino MCP（Codex） | `spawn_slot` 回傳 Win32 error 5，官方問題尚未解決 | Codex 不操作 Rhino，把 Rhino 的部分交給 Claude Code；CADCraft 和純 Python 的部分照常做 |
| cadcraft-cli 0.17.1 | `cadcraft_tool.run()` 用 30000 字分批時超過 Windows 的指令列上限（WinError 206）：JSON 的引號傳給子程序時被跳脫，實際長度比算的長 | `MAX_COMMAND_CHARS` 改成 12000（現行預設）；一批約 12000 字實測可用 |
| Rhino 8 | 布林差集遇到和構件不相交的切除體會回傳空的；薄板的布林常失敗 | 先用包圍盒丟掉不相交的切除體；薄板改用幾何切分（規則 47） |
| Rhino 8 | `Brep.CreateBooleanIntersection` 用範圍框裁切實體常回傳空的 | 規則 48：六個平面依序 `Trim`＋`CapPlanarHoles` |
| Remotion 4.0.541 附的 ffmpeg | 精簡版：沒有 `fade`、`fps`、`tile`、`color` 等濾鏡（`-filters` 只列得到少數，`concat` 有）；`libx264` 可以用 | 抽格用 `-ss` 逐張取；分段影片用 concat demuxer 直接相接；要轉場在合成裡做，或用完整版 ffmpeg |
| Remotion 4.0.541 | 兩個不同合成輸出的影片，一支像素格式是 `yuv420p`、一支是 `yuvj420p`，原因未查 | 直接相接前用 ffprobe 比對編碼、尺寸、幀率、像素格式，不同就先讓輸出設定一致 |
| Rhino 8 | 新建的圖層只改 `IsVisible` 再 `Modify` 關不掉 | 先 `SetPersistentVisibility(False)` 再 `doc.Layers.Modify`（規則 52） |
| Rhino 8 | `doc.Import` 匯入 3dm 不會帶 Named View | 用 `OpenHeadless` 讀 `NamedViews`，匯入後 `doc.NamedViews.Add` 補上；`rhino_slot.load()` 已經這樣做 |
| Rhino 8 | `doc.Objects.Delete(id, quiet)` 刪不掉隱藏、鎖定，或在鎖定、關閉圖層上的物件 | 用 `doc.Objects.Delete(物件, True, True)`（規則 51） |
| Rhino 8 | `doc.Objects.Count` 會把還在復原紀錄裡的物件算進去 | 數量用 `GetObjectList`；重置後 `doc.ClearUndoRecords(True)` |
| Rhino 8 | `doc.Groups.Delete` 之後 `doc.Groups.Count` 不會變小 | 群組數不要拿 `Count` 當依據 |
| Rhino 8 | 斜面貼合的兩件做布林交集，會算出假的重疊（厚 0.003～0.11 mm），網格點法和交線法則會漏抓 | 檢查重疊時把其中一件縮 0.5 mm 再求交集 |
| Git Bash（Windows） | heredoc 裡的 `\\` 會變成 `\`，`\r`、`\t` 開頭的路徑片段被當成控制字元，寫進檔案的文字因此損壞 | 含反斜線的內容不用 heredoc：先用寫檔工具存成檔案，再執行 |
| Rhino MCP | 自己 `spawn_slot` 的第一個 slot 過一陣子被改名並列成 `adopted:true`（aardvark → armadillo、aardvark → axolotl）；之後開的 slot 沒有變。原因未確認 | 認 slot 看 PID 和標記（`rhino_slot.py whoami`），用新的名稱繼續；`close_slot` 會被拒，請使用者關視窗（規則 57） |
| Rhino 8 | `WriteFile` 的 `WriteSelectedObjectsOnly`：隱藏的物件選不到、不會寫出去；寫出去的檔案不保留圖層的鎖定狀態 | 寫之前先顯示、寫完藏回去；`rhino_slot.export_part()` 已經這樣做，並讀回核對件數 |
| Rhino MCP | 子 agent（Agent 工具開的）和主 agent 用同一個 router：`list_slots` 看得到同一批 slot，可以對主 agent 開的 slot 送 `run_python`；工具是延遲載入的，要先 ToolSearch | 主 agent 開 slot、把 slot 名稱和 PID 寫進交給子 agent 的說明（規則 58） |
