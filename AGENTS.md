# 給所有 agent 的入口

這個 repo 是一套給 AI agent 用的工作架構，分三個區，用 git 管理；知識庫是另一個 repo，可以串聯進來：

| 區 | 位置 | 放什麼 |
|---|---|---|
| 技能區 | `workspace.json` 的 `skills.path`（目前是 [`skills/`](skills/README.md)） | 技能的主版本：`skills/<代號>/`，專案的慣例放 `skills/<代號>/profiles/<專案>/` |
| 知識庫（選用） | `workspace.json` 的 `knowledge`：另一個 repo，下載到 `knowledge.path`（預設 `knowledge/llm-wiki/`，不進這個 repo 的 git） | 知識、筆記、技能的來源；入口是知識庫自己的 `AGENTS.md` |
| 工作區 | `work/<專案>/` | 只放檔案，分三層：`raw/<類型>/` 輸入（唯讀）、`working/<日期_內容>/<類型>/` 儲存、`output/<日期_內容>/` 輸出（例如 `20261117_平面圖繪製`） |
| 文件區 | `docs/harness/`、`docs/projects/<專案>/` | 所有流程、規則、文件：共用的流程規則（harness）；每個專案的 PROJECT（事實和成果）、OPEN（還沒解決的）、LOG（變更、交付、問題）和計畫 |

專案清單寫在 `workspace.json`。專案不分模式，每個都有繪圖（drawing）和動畫（animation）。

## 每次開工

1. `python scripts/ws.py status`：有哪些進行中的計畫、從哪裡接續、每個專案還有幾項沒解決。
2. 確認這次是哪個專案，讀 `docs/projects/<專案>/` 的 `README.md`、`PROJECT.md`、`OPEN.md`。`LOG.md` 只在要查某一天的經過時讀；`archive/` 平常不用讀。
3. 讀共用規則 [`docs/harness/DEVELOPMENT.md`](docs/harness/DEVELOPMENT.md)，再依這次的工作讀 `docs/harness/modes/drawing/`（繪圖）或 `docs/harness/modes/animation/`（動畫）。
4. 要操作 Rhino 或 CADCraft：讀 [`docs/harness/RHINO.md`](docs/harness/RHINO.md) 和技能 `ops-001-rhino-cadcraft`。
5. 要用或改技能：讀 [`skills/README.md`](skills/README.md)，`python scripts/ws.py skills` 看安裝狀態。
6. 要查知識或改知識庫：`python scripts/ws.py kb status` 確認有沒有串聯；有的話讀知識庫的入口 `knowledge/llm-wiki/AGENTS.md`（位置以 `workspace.json` 的 `knowledge.path` 為準）。沒有串聯時先問使用者知識庫的 repo 網址，不自己猜。

| 你要做的事 | 讀這個 |
|---|---|
| 做專案的工作（建模、出圖、動畫） | 專案的 README、PROJECT、OPEN，加上 [`docs/harness/`](docs/harness/README.md) |
| 新電腦、新同事第一次用，或工具不見了 | 技能 `setup-001-tools`：`py skills/setup-001-tools/scripts/setup_check.py` |
| 操作 Rhino、CADCraft | [`docs/harness/RHINO.md`](docs/harness/RHINO.md) 和技能 `ops-001-rhino-cadcraft` |
| 新增技能、改進技能 | [`skills/README.md`](skills/README.md) |
| 串聯知識庫、查知識、從知識庫取技能 | 這份的「串聯知識庫」，再讀知識庫的 `AGENTS.md` |
| 改流程規則 | `docs/harness/`，並記 [FEEDBACK](docs/harness/FEEDBACK.md)、[CHANGELOG](docs/harness/CHANGELOG.md) |
| 把專案的經驗整合回技能和流程規則（排程或手動） | [`docs/harness/roles/experience-curator.md`](docs/harness/roles/experience-curator.md) |
| 開新專案（一律登記） | 技能 `ops-007-new-project`：`python skills/ops-007-new-project/scripts/new_project.py <代號> --title "標題"` |
| 看、加、改使用者的待辦（看板） | 技能 `ops-005-task-board`：`python scripts/ws.py board`；卡片的內容只有使用者能決定 |

## 所有角色都要遵守

每條只寫重點，細則在括號裡指的那一節，只有那裡有全文。

**先聽懂再動手**

- 小任務以上，動手前用一句話講出理解：對哪些東西做什麼、做完使用者會看到什麼。只有一種讀法就直接做；有兩種以上讀法才問，問一次（DEVELOPMENT「動手前對齊」）。
- 構件範圍、數量、位置和尺寸、要刪除的範圍、設計取捨，只有使用者能決定。自己推出來的數值先講再用。「其他照你的判斷」不包含增減構件和刪除。
- 同一種做法要套到整層、整棟時，先做一處給使用者看，確認後才全做。
- 使用者的一句話固定代表什麼，看 DEVELOPMENT 的「說法對照」和專案 PROJECT 的「說法對照」；被糾正時在那裡加一列。
- 寫給使用者的文字一律用繁體中文，包括工作中途的進度說明，從第一句就是。英文術語第一次出現時附中文。

**Rhino 和 CADCraft**（全文在 [RHINO](docs/harness/RHINO.md)）

- 第一準則：操作 Rhino 只透過工作階段原生的 Rhino MCP 呼叫 Rhino SDK，不下 Rhino 指令。原生工具沒注入就停止並回報，不自己啟動 router、不模擬鍵盤。兩個例外（白名單對話框、送一次 Esc）見 RHINO。
- 一個 agent 一個自己開的 slot，從頭用到尾，每次呼叫都帶它；另一個 agent 用它自己的 slot。認 slot 看 PID 和標記，改文件前先核對，不是自己的就停。別人開的 Rhino 不碰。
- 會改模型的工作在 slot 的畫面上做，讓使用者即時看到；另存新版本是備份，不能取代在畫面上做。做完不關視窗，使用者說關才關。
- 改幾何的提案先做預覽：原物件不動，改完的樣子放 `90_預覽::<主題>`、單獨顯示並選取給使用者看，使用者說「做」才套用（技能 `ops-002-preview-edit`，RHINO「在畫面上做」）。
- 主 agent 要派子 agent 做 Rhino 的工作時，先開好對應數量的 slot、一個子 agent 分一個；各做各的圖層，由主 agent 合併。一個工作階段預設最多 3 個 slot，第 4 個以上先問使用者。
- 使用者要看某個 3dm 時，由 agent 載進自己的 slot，不叫使用者自己開。
- DWG 交給 `cadcraft-cli`，不用 Rhino 的 `open_doc`；讀 3dm 用 `RhinoDoc.OpenHeadless`。
- 一件工作一支腳本、用 `ops-001` 的 `rhino_run.py` 一次送出；列舉、檢查、刪除都含隱藏和鎖定的物件；同一步最多重試一次，第二次失敗就停止並回報。

**工作的份量和紀錄**

- 流程的份量跟著工作大小走：只讀取的查詢直接做；一次對話做得完、範圍清楚、不改規格的小任務不開計畫，做完在專案 LOG 記一筆；其餘才開計畫（DEVELOPMENT「工作分級」）。安全規則不分大小都要遵守。
- 專案的事實只寫在專案的 `PROJECT.md`；還沒解決的只寫在 `OPEN.md`；流程規則只寫在 `docs/harness/`；技能只寫在 `skills/`。不在別處複製。
- 先補這次需要的資訊再動手，不猜指令、尺寸、公差、版本或工具名稱。修改後驗收；沒有執行的檢查不得標通過。
- 來源（`raw/`）不覆寫，交付用沒用過的新版本；待審查不得標成已接受。
- 文件和腳本裡的路徑一律相對於 repo 根目錄，不寫磁碟代號（DEVELOPMENT「路徑怎麼寫」）。
- 一個案子開一個專案。開新專案一律建立並登記（技能 `ops-007-new-project`），代號用英文小寫、模式不用問（一律全部）；給了檔案路徑就複製進 `raw/`；只貼 repo 外的路徑、沒說做什麼時先問；之前沒登記的專案第一次要交付前先登記（DEVELOPMENT 對應的三節）。
- 記憶體只在三種情況前查：用 IfcOpenShell 讀寫 IFC、多程序計算、模型檔超過 200 MB 要開第 2 個以上的 Rhino slot（`python scripts/ws.py mem --need <GB>`）。不夠就把數字告訴使用者、問一次；程序因記憶體不足崩潰時不重試（DEVELOPMENT「記憶體」）。

**git、技能、知識庫**

- 案件資料只進一部分：`work/<專案>/` 的腳本、JSON、CSV 進 git，其他類型（3dm、PDF、圖片等）只在本機；新專案第一次 commit 前在根目錄的 `.gitignore` 加一段。專案另有決定的照那個決定（DEVELOPMENT「Git」）。
- 整個任務完成而且 `python scripts/ws.py check` 通過才 commit，只納入這次的變更，不自動 push。一律在 `main` 上工作，不開分支。唯一的例外是雲端工作階段（DEVELOPMENT「雲端工作階段」）。
- 技能只改主版本（`skills/<代號>/`），改完用 `python scripts/ws.py install <代號>` 更新 `.claude/skills/` 和 `.agents/skills/` 兩份副本，不手改副本。工作中發現技能的問題，先記在專案的 LOG。
- 知識庫的改動在知識庫的 repo commit，不 commit 進這個 repo。
- 技能和筆記不是設計依據。實際設計以現行規範原文和專業簽證為準。

## 依模式的重點

細則在 `docs/harness/`，這裡只列每次都要記得的事。Claude Code 和 Codex 讀的是同一份，不在 `.claude/` 或 `.agents/` 另寫規則。

- **所有專案**：開工先跑 `python scripts/ws.py status`。規格先於執行；驗收要有證據，沒測不能通過；續作從 tasks 的階段表接續，每個階段依 DEVELOPMENT 存檔。結束時更新專案的 PROJECT（成果和狀態）、OPEN（還沒解決的）和 LOG 並依規則歸檔。task 等級的修改不備份，實質改變 specs 才在變更前備份受影響的工作檔一次。問題記在專案的 LOG，還沒解決的列進 OPEN，規則本身的問題記在 `docs/harness/FEEDBACK.md`。
- **交付**：來源不覆寫，交付存新版本，寫入前確認位置和版本沒有用過；待審查不得標成已接受。交付紀錄寫在專案 LOG 的「交付」表。
- **繪圖（drawing）**：讀 `docs/harness/modes/drawing/`。草圖 → Rhino → DWG → CADCraft → PDF，每個階段存檔並記來源版本。草圖一定要貼進 Rhino 校正比例，立面向使用者確認，以規則重建比對殘差、不逐線描（DRAWING 的 D1）。用 CADCraft 出 PDF 照 CADCRAFT-PLOT：預設的文字標註樣式和列印樣式表、引線一律用多重引線、全彩物件疊印保留顏色、出圖後跑文字碰撞檢查 0 處才通過。
- **動畫（animation）**：讀 `docs/harness/modes/animation/`。普通 Rhino group 作組裝單元，重疊或跨樓層要先釐清；先編號，使用者核准後才匯出；構件之間的相依只提建議。逐格以絕對幀數計算，保持 GUID／單元對應、組內剛性和終態。JSON／GLB／設定／影片同修訂並記 SHA256，bundle 不等於影片。順序審查用預覽，沒要求不輸出影片。

## 串聯知識庫

工作架構和知識庫是兩個 repo，各自下載、各自 commit。工作架構只在 `workspace.json` 的 `knowledge` 記知識庫的網址（`repo`）和本機位置（`path`），知識庫的內容不進這個 repo。

1. 串聯：`python scripts/ws.py kb link <知識庫 repo 網址>`，下載到 `knowledge/llm-wiki/`；知識庫已經在本機別的地方時，用 `python scripts/ws.py kb link <那個資料夾>`。
2. 換電腦：clone 工作架構後跑一次 `python scripts/ws.py kb link`，照 `workspace.json` 記的網址重新下載。
3. 更新：`python scripts/ws.py kb pull`；狀態：`python scripts/ws.py kb status`。
4. 從知識庫取技能：`python scripts/ws.py kb skill <代號> --bare`（或 `--profile <專案主題>`、`--public`），輸出到 `skills/<代號>/` 並裝到兩邊。專案裡改進了，`python scripts/ws.py kb ingest-skill <代號>` 帶回知識庫的 `incoming/`，在知識庫那邊照它的 MAINTAINING 合併、升版、commit，再 `kb skill` 重新取回來。
5. `ws.py check` 在有串聯時順便跑知識庫的檢查；沒串聯或還沒下載只會提示，不算錯誤。

## 指令

全部只用 Python 標準庫。Windows 上把 `python` 換成 `py`。

```bash
python scripts/ws.py status                                   # 進行中的計畫、下一步、每個專案還有幾項沒解決
python scripts/ws.py check                                    # 檢查工作架構和技能；有串知識庫時順便跑知識庫的檢查
python scripts/ws.py new plan <專案> <英文名稱> --title "標題"   # 開新計畫
python scripts/ws.py new project <代號> --mode drawing,animation --title "標題"   # 建立完整／已登記專案
python scripts/ws.py file <專案> <檔案...>                     # 把使用者給的檔案依類型放進 raw/，印出 SHA256
python scripts/ws.py skills                                   # 已安裝的技能和主版本的比較
python scripts/ws.py mem --need 4                             # 讀寫 IFC、多程序計算前查記憶體；退出碼不是 0 就告訴使用者
python scripts/ws.py new skill rhino-001-roof-panels         # 從範本建立新技能
python scripts/ws.py kb link <知識庫 repo 網址>                # 串聯知識庫（下載到 knowledge/llm-wiki/）
python scripts/ws.py kb query search 搭接                      # 在知識庫查詢（後面的參數照知識庫自己的指令）
python scripts/ws.py kb skill <代號> --bare                    # 從知識庫取技能到 skills/ 並安裝
python scripts/ws.py install <代號> --profile <專案>   # 從 skills/ 安裝或更新技能（Claude 和 Codex 兩邊同時）；--all 全部
```
