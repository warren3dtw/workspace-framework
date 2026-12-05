# 工作架構（空框架）

給設計師和 AI 助理（Claude Code、Codex）一起工作用的資料夾。你用平常講話的方式交代工作，AI 助理照這裡寫好的規則去做：檔案放哪裡、做之前先確認什麼、做完怎麼檢查、紀錄寫在哪裡。

這是空的框架：沒有任何專案，下載後從建立自己的第一個專案開始。

## 你會得到什麼

- **固定的資料夾**：每個專案的檔案分成「你給的原始檔」「工作中的檔案」「交出去的成果」三層，原始檔不會被改掉。
- **待辦清單（看板）**：你自己的待辦，分成可能新增、待辦、進行中、待審查、完成五欄。內容只有你能決定，AI 助理只會在開始做和做完時幫你移動卡片。
- **每個專案的紀錄**：專案的事實、還沒解決的事、每天做了什麼，換一台電腦或隔幾天再做都接得上。
- **做事的規則**：先聽懂再動手、要刪除或增減構件先問你、改模型先給你看預覽、沒檢查過的不說通過。
- **操作 Rhino 和 CADCraft 的守則**（選用）：有裝 Rhino 8 和 CADCraft 時，AI 助理照這些守則建模、出圖。

## 需要準備什麼

| 必要 | 選用 |
|---|---|
| Python 3、git | Rhino 8 和 Rhino MCP（要讓 AI 助理操作 Rhino） |
| Claude Code 或 Codex | CADCraft（要處理 DWG、出 PDF） |

## 開始用

1. 把這個 repo 複製成自己的（放案件資料的 repo 請設成私人），下載到電腦。
2. 用 Claude Code 或 Codex 開啟這個資料夾。
3. 直接跟 AI 助理講話，例如第一句說「幫我設定環境」。

AI 助理一開工會自己讀 `AGENTS.md`，你不需要記指令。

## 平常怎麼說

| 你說 | AI 助理會做的事 |
|---|---|
| 「幫我設定環境」 | 檢查這台電腦缺什麼工具，一項一項告訴你怎麼補；要安裝前會先問你 |
| 「開新專案，名稱：某某住宅」 | 建立專案的資料夾和紀錄檔，並登記起來 |
| 「開新專案，檔案在〈路徑〉」 | 建立專案，並把你給的檔案複製進專案的原始檔資料夾 |
| 「看板」「加到待辦：……」「這張完成了」 | 顯示或修改你的待辦清單，照你的原話寫 |
| 「現在做到哪裡」 | 列出進行中的工作、下一步、還沒解決的事 |
| 「先給我看，不要動原本的」 | 在 Rhino 做預覽，你說「做」才真的修改 |
| 提示開頭打「Sel」 | 只處理你在 Rhino 已經選好的物件 |
| 提示開頭打「Check」 | 你手動改過模型之後，讓 AI 助理比對並記下你改了什麼 |

## 資料夾

```
work/<專案>/raw/        你給的原始檔（只讀，不會被修改）
work/<專案>/working/    工作中的檔案
work/<專案>/output/     交給你的成果，一次交付一個資料夾
docs/BOARD.md           你的待辦清單（看板）
docs/projects/<專案>/   專案的說明和紀錄
docs/harness/           所有專案共用的做事規則
skills/                 技能：AI 助理做特定工作的步驟和腳本
knowledge/              知識庫（選用，另一個 repo）
AGENTS.md  CLAUDE.md    AI 助理的入口，開工先讀這裡
workspace.json          設定：有哪些專案、技能和知識庫在哪裡
scripts/ws.py           框架的工具（只用 Python 內建功能）
```

## 名詞對照

文件裡有一些英文名稱，是檔名和資料夾名，意思如下：

| 文件裡的字 | 意思 |
|---|---|
| agent | AI 助理（Claude Code、Codex） |
| repo | 用 git 管理的專案資料夾，可以放在 GitHub |
| commit、push | 把變更存成一個版本、上傳到 GitHub |
| harness（`docs/harness/`） | 流程規則：所有專案共用的做事方法 |
| skill（`skills/`） | 技能：做某一種工作的步驟說明和腳本 |
| `PROJECT.md` | 專案的事實：這個案子是什麼、目前的成果和狀態 |
| `OPEN.md` | 還沒解決的事：等你決定或等資料的項目 |
| `LOG.md` | 工作紀錄：哪一天改了什麼、交付了什麼、遇到什麼問題 |
| `BOARD.md` | 看板：你的待辦清單 |
| plan、specs、tasks | 比較大的工作才有的三份文件：計畫、規格（要做成什麼樣）、步驟表（做到哪裡） |
| raw、working、output | 專案檔案的三層：輸入、工作中、輸出 |
| slot | AI 助理自己開的一個 Rhino 視窗 |
| profile | 某個專案專用的技能設定（圖層名稱、命名慣例等） |
| hook | 自動攔截：AI 助理要做危險動作前先擋下來的檢查 |
| CTB | 列印樣式表：出圖時每個顏色印成什麼顏色和線寬 |

## 框架附的技能

框架只附做事流程用的技能，不附專業技能（建模、數量計算、IFC 這類）；專業技能照自己的做法建立：對 AI 助理說「建立新技能」。

| 技能 | 用途 |
|---|---|
| `setup-001-tools` | 新電腦、新同事第一次用：檢查和安裝工具 |
| `ops-001-rhino-cadcraft` | 操作 Rhino 和 CADCraft 的守則 |
| `ops-002-preview-edit` | 改模型先做預覽，確認後才套用 |
| `ops-003-prompt-prefix` | 提示開頭的固定字：Sel、Check |
| `ops-005-task-board` | 看板（待辦清單） |
| `ops-007-new-project` | 開新專案 |

## 換成自己的圖面標準

框架附的文字標註樣式和列印樣式表只是範例，請換成自己事務所的：

- 文字與標註樣式：`docs/harness/modes/drawing/annotation-styles/`
- 列印樣式表（CTB）：`docs/harness/modes/drawing/plot-styles/`

## 知識庫（選用）

知識庫是另一個 repo，用來放筆記、參考資料和技能的來源。空的知識庫框架在 [knowledge-framework](https://github.com/warren3dtw/knowledge-framework)；`workspace.json` 的 `knowledge.repo` 預設指到它，用自己的知識庫時換成自己的網址。對 AI 助理說「串聯知識庫」，或自己下指令：

```bash
python scripts/ws.py kb link <知識庫 repo 網址>
```

細節見 `AGENTS.md` 的「串聯知識庫」。

## 想自己下指令時

Windows 上把 `python` 換成 `py`。

```bash
python scripts/ws.py status        # 進行中的工作、下一步、待辦
python scripts/ws.py check         # 檢查框架有沒有壞掉
python scripts/ws.py board         # 看板
python scripts/ws.py board open    # 用網頁開看板，可以拖曳卡片
```

## 注意

- 放了案件資料的 repo 要維持私人。
- 技能和規則是工作方法，不是設計依據。實際設計以現行規範原文和專業簽證為準。
