---
name: ops-003-prompt-prefix
description: ops-003-prompt-prefix：使用者在提示詞最前面打的固定字。Sel＝使用者已經在 Rhino 選好要 agent 修改或確認的物件，先讀自己 slot 的選取並講出來，這次只對這些物件做。Check＝使用者手動調整過模型，拿 slot 現在的樣子和上一次的快照比，列出新增、刪除、改形狀、移動、換圖層、改名、改屬性的物件，記錄下來，再更新快照。附 prefix_state.py（sel、snap、check）和 snapshot_diff.py。提示詞開頭是「Sel」「Check」（大小寫都算）時使用；agent 自己載入檔案或改完模型後也用它記快照。
metadata:
  version: "0.1.0"
  status: "draft"
---

> 草稿：這個技能還沒有經過作者確認。

用完會得到：Sel——agent 確實知道使用者選了哪幾件才動手；Check——一份「使用者手動改了什麼」的紀錄，之後的工作以改過的模型為準。

## 何時使用

- 提示詞最前面是 `Sel` 或 `Check`（大小寫都算，後面可以接其他指示）。
- agent 把檔案載進 slot 之後、每次改完模型之後：記快照（`snap`），下一次 Check 才分得出哪些是使用者改的。
- 不要用在：比對兩個 3dm 檔的構件；使用者自己開的 Rhino（不是 agent 的 slot，照 RHINO 請使用者存檔再載入）。

## 開始前需要

- 技能 `ops-001-rhino-cadcraft`：自己的 slot、腳本用 `rhino_run.py` 送出。這個技能的三個動作都不改 slot 的文件，用 `readonly: True` 送。
- 沒有自己的 slot 時：告訴使用者目前沒有 agent 開的 Rhino，問要看哪個檔，不去讀別人的 slot。

## 規則

**Sel**

1. 先讀選取（`ACTION: "sel"`），用一句話講出件數、名稱、圖層，再做後面的指示；這次的指示只對這些物件做。
2. 沒有選到東西就停下來問，不憑名稱或上一次的選取猜。
3. 選取只代表「對象」，要改還是要確認照後面的文字；改幾何照 `ops-002-preview-edit` 先預覽。〔說法對照〕
4. 後面要分好幾步做時，把 ID 記下來用 ID 做，不要每一步重讀選取（使用者可能已經取消選取）。

**Check**

5. Check 代表使用者手動調整過模型：先跑 `ACTION: "check"`，把差異講給使用者聽並記錄，之後的工作以現在的模型為準，不把使用者的修改改回去。
6. 記錄的內容：新增、刪除、改形狀（體積和外框前後）、移動（位移量）、換圖層、改名、改屬性（User Text）、新增或刪除的圖層。只是隱藏、顯示、鎖定的不算調整模型，只報件數。
7. 記在哪裡：完整的報告存 `work/<專案>/working/<日期>_手動調整/data/check_<時分秒>.json`；已登記的專案在 LOG 當天加一行摘要（哪幾件、改了什麼、報告路徑），僅工作資料夾專案寫在 commit 訊息。〔DEVELOPMENT「專案文件」〕
8. 看不出原因的差異（例如使用者沒提到的刪除、實體變成不封閉）列出來問一次，不自己修。
9. Check 之後快照更新成現在的樣子，下一次 Check 只列之後的修改。〔經驗〕
10. **agent 自己改完模型要記快照**（`ACTION: "snap"`）：載入檔案之後、每次套用修改之後。沒記的話，下一次 Check 會把 agent 的修改也算成使用者的。沒有快照時 `check` 會改和標記裡的來源檔比，回傳的 `baseline` 寫 `source`，這時要把 agent 自己做過的修改從清單裡分出來講。〔經驗〕

## 步驟

送法（三個動作相同，只換 `ACTION`）：

    RUN = {"script": "skills/ops-003-prompt-prefix/scripts/prefix_state.py", "readonly": True,
           "vars": {"ACTION": "check", "PROJECT": "<專案>", "AGENT": "main",
                    "OUT": "work/<專案>/working/<日期>_手動調整/data/check_<時分秒>.json"}}

1. `sel`：回傳 `n`、`by_layer`、每件的 ID、名稱、圖層、類型、外框大小、體積。
2. `snap`：回傳件數、圖層數。快照在 `.runtime/rhino-mcp/snapshots/<專案>__<agent>.json`（本機狀態，不進 git）。
3. `check`：回傳 `baseline`、`summary`（每一類幾件）、各類清單、`model_changed`。`OUT` 已經存在會拒絕。`UPDATE: False` 時不更新快照（只想看、不想記的時候）。
4. 照規則 5～8 回報和記錄。回報時每一件講名稱（沒有名稱講圖層和 ID 前 8 碼）、改了什麼、量是多少。

## 怎麼確認做對了

- 剛 `snap` 完馬上 `check`：`summary` 全部是 0、`model_changed` 是 false。
- `scripts/test_snapshot_diff.py`（只用標準庫）通過。
- 驗收題在 `tests.md`。

## 限制

- 幾何有沒有變是比 Rhino 的資料檢查碼（`DataCRC`）：只要資料不同就算變，不管差多少；差多少看體積和外框。
- 物件數超過 `VOL_MAX`（預設 5,000）時快照不算體積（幾萬件要算好幾分鐘），改形狀只報外框和面數。
- 使用者刪掉再重畫同一件，會列成一件刪除加一件新增（ID 不同）。
- 沒有快照、改和來源檔比的時候要讀檔，幾百件的模型也可能超過兩分鐘，MCP 呼叫會轉到背景，等結果回來再回報。
- 預覽物件（`90_預覽`）也會被算進去；有未套用的預覽時，回報裡分開講。
