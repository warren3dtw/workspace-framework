# Rhino 與 CADCraft 的操作

Rhino MCP 和 CADCraft 的操作規定只寫在這一頁；AGENTS、DEVELOPMENT、各模式的 MODELING 都指到這裡，不另外抄。腳本怎麼寫、工具有哪些怪行為，在技能 `ops-001-rhino-cadcraft`；工具連線的設定和修復在 `setup-001-tools`。工具的版本和入口記在 [ENVIRONMENT](ENVIRONMENT.md)。

## 第一準則

操作 Rhino 一律透過目前工作階段原生提供的 Rhino MCP 呼叫 Rhino SDK（RhinoCommon），不下 Rhino 指令。

- 開檔、存檔、建模、修改、查詢、匯出都寫成 SDK 腳本，用 `run_python`／`run_csharp` 送出。不用 `run_command`，腳本裡不用 `RhinoApp.RunScript`、`rs.Command`。
- 原生 Rhino MCP 工具沒有注入時停止並回報。不自行啟動 router、不建 stdio 橋接、不模擬鍵盤。
- SDK 做不到就說做不到，停止並回報，不改走指令繞過。
- 例外一：Rhino 的對話框擋住 MCP 時，用 `rhino_dialogs.py` 讀出是哪個視窗，只關白名單裡的（直接觸發按鈕，不送按鍵、不點座標）。不在白名單的停止並回報；新增白名單先問使用者。
- 例外二：腳本空回傳、沒有對話框、送 `print` 也是空的時，用 `rhino_dialogs.py esc --pid <自己 slot 的 PID>` 送一次 Esc，再送 `print` 確認。仍然卡住就停，請使用者在 Rhino 按 Esc。

Claude Code 的攔截腳本會擋掉其中幾種寫法，清單見 [HOOKS](HOOKS.md)；Codex 沒有攔截，靠規則遵守。

## 用哪個工具

| 要做的事 | 用 | 不用 |
|---|---|---|
| 讀、改 DWG／DXF，排版，出 PDF | `cadcraft-cli`（經技能的 `cadcraft_tool.py`） | Rhino 的 `open_doc` |
| 只是查一個 3dm（盤點、量測、取資料），不用給使用者看 | 腳本裡 `RhinoDoc.OpenHeadless` | `open_doc`、`RhinoDoc.Open` |
| 修改模型、加標記、做檢查給使用者看 | 先把檔案載進自己的 slot，在畫面上做（見「在畫面上做」） | 用 `OpenHeadless` 在背後改完才叫使用者開檔 |
| 建模、修改、Make2D、匯出 | `run_python`／`run_csharp` 呼叫 RhinoCommon | `run_command` |
| 使用者要在 Rhino 看某個檔 | 技能的 `rhino_slot.py`：重置 slot 再載入（見「使用者要看檔時」） | 叫使用者自己開、`RhinoDoc.Open` |
| 另存新版本（備份、交付） | `rhino_slot.py` 的 `save`：從 slot 另存新檔並讀回核對 | `save_doc` 覆寫、請使用者按 Ctrl+S |

`open_doc` 實際是匯入，不採用檔案的單位和公差；`RhinoDoc.Open` 會換掉文件，router 會失去 slot。兩個都不用。更細的對照表在技能 `ops-001` 的規則一。

## 開工（照順序，同一個工作階段做一次）

1. `list_slots`。這個 agent 還沒有自己的 slot：先在背景啟動 `rhino_dialogs.py watch`，再 `spawn_slot`，記下回傳的 **PID 和 port**。
2. 用 `ops-001` 的 lease 腳本（`rhino_slot_lease.py`）登記：專案、owner（這個工作階段）、role（主 agent 是 `main`）、PID、port、負責的範圍（`--write-scope`）。只讀取的查詢不必登記，但仍用自己建立的 slot。
3. `run_python` 送技能的 `rhino_preflight.py`：版本、文件、單位、公差、物件數（含隱藏和鎖定）、slot 標記。同一個 slot、同一份文件不重做。
4. 把要做的檔案載進 slot（`rhino_slot.py` 的 `load`，帶 `AGENT`），或對空白的 slot `claim`，寫入標記（專案、agent、來源檔）。

之後這個 agent 的所有 Rhino 工作都在這個 slot 做，不另外開、不換。開第一個 Rhino slot 和開 3dm 之前不查記憶體；要查的情況（包括大模型要開第 2 個 slot）見 [DEVELOPMENT](DEVELOPMENT.md) 的「記憶體」。

## 在畫面上做

使用者要即時看到 agent 做了什麼，才能當場說哪裡要修。另存新檔是備份，不能取代在畫面上做。

- **會改模型的工作，在 slot 的文件上做**：建模、切割、放零件、加標記、套圖層、做檢查結果的標示，都先把檔案載進自己的 slot，直接改畫面上的文件。不用 `OpenHeadless` 在背後改完、存檔，再叫使用者開檔確認。
- **每做完一段就讓畫面更新**：腳本結束時重繪；一件工作分好幾步時，每一步結束畫面上就看得到那一步的結果，並用一句話告訴使用者這一步做了什麼、在哪裡。
- **改幾何先做預覽，原物件不動**：切割、分割、移位、布林、換構件這類提案，先照技能 `ops-002-preview-edit` 把改完的樣子做在 `90_預覽::<主題>` 圖層（分色），只顯示相關物件並選取、縮放，自己截圖核對過再請使用者在 Rhino 看；使用者在預覽上圈的問題只改預覽；使用者說「做」才套用到原物件（保留 ID 和屬性），套用後清掉預覽、恢復顯示。只用文字或座標表格說明提案不夠。使用者明講「直接改」的小修改可以不做預覽，但先講要改什麼。
- **另存新版本是備份**：每個階段結束、或要交付時，用 `rhino_slot.py` 的 `save` 從 slot 另存新檔（不覆寫、讀回核對、記 SHA256）。存檔之後繼續在同一個 slot 做。
- **`OpenHeadless` 只用在不需要看的事**：盤點、量測、比對兩個檔、讀回核對、把來源檔載進 slot。
- 大量新增或修改時先關重繪、結束打開，是為了速度；不是把過程藏起來。

## 每次送腳本

- 每次呼叫明確帶自己的 slot，不依預設 slot。**認自己的 slot 看 PID 和標記，不看名稱**：router 會把 slot 改名、改列成 `adopted`（見「出錯時」）；名稱變了就用 `list_slots` 找同一個 PID，送 `rhino_slot.py` 的 `whoami` 確認標記是自己的，再用新的名稱繼續。PID 不是自己開的、或標記不是自己的，一律不碰。
- **改 slot 文件之前先核對標記**：用 `ops-001` 的 `rhino_run.py` 送腳本，它會先核對標記（專案和 agent），再執行，出錯時印 traceback。標記不見或不是這個專案的，代表使用者在這個視窗開了別的檔；agent 不對代表送錯 slot。停下來，把讀到的文件名稱和物件數告訴使用者，不送修改。
- 一件工作寫成一支腳本、一次送出，最後印一段 JSON 結果。不一個物件一次呼叫。腳本放在 `working/<日期_內容>/script/`，用 `rhino_run.py` 送出（新寫法的大寫變數和舊寫法的參數區都能送）。
- 出錯要印 traceback，才不會看起來像空回傳：用 `rhino_run.py` 送就有；自己寫的腳本用 `rhino_common.py` 的 `emit()`，或照 `rhino_task_template.py` 寫。
- 腳本用注入的 `__rhino_doc__`，不用 `scriptcontext.doc`、`RhinoDoc.ActiveDoc`。
- **隱藏和鎖定的物件一律算進去**：列舉、計數、檢查都含隱藏和鎖定物件，以及關閉、鎖定圖層上的物件。用 `rhino_common.py` 的 `all_objects()` 和 `delete_all()`，不靠預設的列舉，也不要每支腳本各寫一份。
- 數量、尺寸用 SDK 的數值確認，不靠截圖。寫檔後讀回檔案核對，不只看腳本當下的結果。
- 一次呼叫的上限是五分鐘（Claude Code 由 `.claude/settings.json` 的 `MCP_TOOL_TIMEOUT` 強制）。預期會超過的工作先拆小，送出前告訴使用者預計多久。逾時不代表腳本停了，Rhino 可能還在跑。

## 出錯時

- **同一步最多重試一次**，重試前先用 `list_slots`、`get_context` 找原因。第二次失敗就停止並回報，不換另一種做法碰運氣。
- **空回傳**：先確認腳本有印結果 → `rhino_dialogs.py list` 看有沒有對話框 → 沒有就送一次 Esc（例外二）→ 還是空的就停。
- **`rhino_closed` 或 slot 不見**：先問使用者是不是關掉了那個 Rhino 視窗，再重開 slot、重新載入一次。原因不明就不重試。
- **slot 被改名、變成 `adopted`**（已知行為，多半發生在 port 10500 的第一個 slot，原因未確認）：它還是同一個 Rhino，`run_python` 照常可用。用 `whoami` 確認 PID 和標記是自己的就繼續用新的名稱。之後 `close_slot` 會被拒：要關的時候回報 PID，請使用者關那個視窗。
- **呼叫大約兩分鐘沒回來、回傳是空的**：長的呼叫可能在設定的五分鐘上限之前就被轉到背景，回傳是空的，但 Rhino 會跑完。先看輸出檔有沒有寫出來、再送 `whoami`，不要重送同一支腳本。
- 留下來的 lease（Rhino 程序已經不在）列給使用者，使用者同意才釋放。

## 自己的 Rhino 和使用者的 Rhino

- 自己建立的 slot 可以照使用者的指令直接操作：使用者說「打開」「顯示」「隱藏」「套上」，就在那個視窗做，不另外產生檢查檔。
- **做完不關，使用者說關才關**：一件工作做完先 `save` 另存新版本，視窗留著給使用者看和繼續下指令。回報時說這個視窗是哪個 agent 的（PID）、裡面是哪個檔、存到哪一版。使用者說關、或對話要結束前問過一次，才 `close_slot` 並釋放 lease。
- 使用者自己開的 Rhino（檔案總管、File > Open）不是自己的 slot，不送腳本。要接手時，請使用者在那個 Rhino 存檔，再載進自己的 slot。
- 不關閉使用者管理的實例。`close_doc`、`close_slot` 可能丟棄沒存的內容，關閉前確認已存。
- `save_doc` 會直接覆寫；交付用沒用過的新版本檔名。

## 使用者要看檔時

使用者說「打開這個檔」「幫我打開今天的檔案」時，由 agent 開，不叫使用者自己開。

1. 用 `rhino_slot.py` 的 `load`：它把 slot 重置成空白文件（鎖定、關閉的圖層一併處理，清掉復原紀錄），用 `OpenHeadless` 讀那個檔，把單位、公差、圖層、block、物件、Named View 帶進 slot，寫入標記，最後核對件數和圖層數和檔案相同。
2. slot 裡原本有別的檔時直接換，不一件一件刪、不先問。但原本的內容有沒存的修改時，`load` 會拒絕：先另存新版本，再帶 `DISCARD=True` 重送。
3. 告訴使用者兩件事：Rhino 標題會顯示「未命名」，內容和檔案相同；要存的話由 agent 另存新版本，不要按 Ctrl+S。
4. 之後的隱藏、顯示、套圖層、加標記，都直接改這個視窗。

## 在 Rhino 給使用者看問題

檢查找到的問題位置（幾何檢查、碰撞、開孔、細部疑點）要給使用者確認時，每一處都做成可以直接跳過去看的視角，不只放一堆標記點。

- **標記**：每一處放一個 TextDot，文字寫「編號 構件 尺寸或說明」，依類別分子圖層；dot 的 User Text 記相關物件的 GUID。
- **Named View**：一件構件建一個，名稱是「構件（處數：編號…）」，例如 `W01（3：A001 B002 B003）`；鏡頭從板面法線方向看，縮放到整件和它上面所有 dot。不要一處一個。
- **只顯示相關的物件**：無關的物件先隱藏。隱藏的物件 ID 和建立的 Named View 名稱寫進狀態檔，還原時照狀態檔做，不憑記憶。
- **使用者判定**：使用者說某一處取消，就刪掉那一處的 dot，重建那件構件的 Named View，原因寫進判定檔；同一個物件造成的其他處一併列出。
- **看完再清理**：使用者說看完，才把隱藏的物件顯示回來、刪掉這次建立的 Named View；dot 留不留照使用者的意思。
- 靠程式分類判斷出來的問題標「待確認」，使用者目視確認才算問題。
- Snapshots 做不到：Rhino 8 的 `SnapshotTable` 只能讀名稱、不能建立，所以用 Named View 加隱藏物件代替。

## 一個 agent 一個 slot

- **一個 agent 用一個自己開的 slot，從頭用到尾**。另一個 agent（另一個工作階段）開工時開它自己的 slot，各做各的，不共用、不接管。同一個專案可以同時有好幾個 agent、好幾個 slot。
- router 是工作階段自動啟動的原生程序，不手動再啟動。
- **lease 一個 agent 一筆**：登記專案、owner、role、PID、port、文件和負責的範圍（`write_scope`）。同一個 Rhino（PID、port）不能有兩筆；同一個 agent 不能有兩個 slot；同一個專案的每個 agent 要寫各自負責的範圍，兩個一樣會被拒絕。slot 的名稱每個 router 各自取、會重複也會被改，不拿來比。`.runtime/rhino-mcp/` 是本機狀態，不進 git。
- lease 衝突時停止並回報，不自動釋放、關閉或接管。`rhino_slot_lease.py list` 會標出 Rhino 程序已經不在的 lease，列給使用者，使用者同意才釋放。
- **多個 agent 改同一個模型：各做各的圖層，主 agent 合併**。每個 slot 裡是那個模型的一份複本。開工時先分好每個 agent 負責的範圍（例如各做一個樓層），每個 agent 只在自己負責的圖層新增或修改，不動別人的。做完用 `rhino_slot.py` 的 `export` 把自己的圖層存成零件檔；主 agent 用 `merge` 一個一個併進主 slot、逐檔核對件數，再 `save` 成一個新版本。使用者在各 slot 看過程，在主 slot 看合併結果。

### 主 agent 帶子 agent

- 子 agent 可以操作 Rhino（子 agent 載入 `mcp__rhino__*` 工具後，可以對主 agent 開給它的 slot 送腳本）。
- **由主 agent 開好 slot 再分配**：要幾個子 agent 做 Rhino 的工作，主 agent 就先開幾個 slot，每個登記一筆 lease（role 是 `sub-1`、`sub-2`…，各有自己的 `write_scope`），把底圖載進去（`load` 帶 `AGENT="sub-1"`）。子 agent 不自己開 slot。
- **交給子 agent 的說明要寫清楚**：它的 slot 名稱、PID、專案、`AGENT` 名稱、負責的圖層、不能碰的 slot、零件檔要存到哪裡。子 agent 每次送腳本都帶那個 slot，用 `rhino_run.py`（`agent` 填它自己的名稱），送錯 slot 會被標記擋下。
- 子 agent 做完回報零件檔的路徑和件數，不自己合併、不關 slot。主 agent 合併、核對、另存之後，把結果告訴使用者；子 agent 的視窗留到使用者看過、說可以關。
- **slot 的數量**：跟著工作需要，不多開，開之前把數量告訴使用者。一個工作階段預設最多 3 個（主 agent 1 個、子 agent 2 個）；要開第 4 個以上先問使用者，同意了才開。需要的子 agent 比 slot 多時分批做。
- **大模型先查記憶體**：每個 slot 都載一份模型。模型檔超過 200 MB 時，開第 2 個 slot 之前先跑 `python scripts/ws.py mem --need <GB>`（估法：slot 數 × 檔案大小 × 3；這個倍數是估的，還沒有量過），不夠就把數字告訴使用者、問一次（[DEVELOPMENT](DEVELOPMENT.md) 的「記憶體」）。
- Codex 建不了自己的 slot 時，Codex 不操作 Rhino，Rhino 的部分交給 Claude Code；CADCraft 和純 Python 的部分照常做。

## CADCraft

- 入口是 `cadcraft-cli`：每次 `run` 是獨立的工作階段，不碰使用者開著的 CADCraft。可以一次寫完、之後要重跑的工作（建圖、批次出 PDF）用它。
- CADCraft 的 MCP 是選用的，有沒有註冊、怎麼註冊的看 ENVIRONMENT。註冊成 `--connect` 時連的是使用者開著的 CADCraft 視窗。`mcp__cadcraft__*` 只在使用者要看著 agent 畫、或明講要用 MCP 時才用；用 `execute`，不用 `command_line`。
- MCP 的 `save` 沒有 CLI 的保護：只開 `working/` 的工作副本，交付另存新版本。
- `run --export` 和 `convert` 只輸出模型空間；正式圖紙用 `plot` 指定版面。出圖照 [CADCRAFT-PLOT](modes/drawing/CADCRAFT-PLOT.md)。
- 錯誤看兩個地方：退出碼，以及每列回傳的 `error`。`cadcraft_tool.run()` 兩個都檢查。
