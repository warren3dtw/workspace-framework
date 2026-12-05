---
name: ops-007-new-project
description: ops-007-new-project：新建專案，一律建立並登記。使用者說開新專案時，問清楚代號（英文小寫、連字號）和標題（案名），模式不用問（專案不分模式，一律全部），用 new_project.py 一次做完：登記 workspace.json、建 docs/projects/<代號>/（README、PROJECT、OPEN、LOG、plans）和 work/<代號>/ 的 raw、working、output、在 .gitignore 加這個專案的一段（只進腳本、JSON、CSV）、把使用者給的檔案複製進 raw/，再讀回確認。登記後看板的專案選單和 ws.py status 才看得到它。不再有只建資料夾、不登記的做法。使用者說「開新專案」「新建專案」「在 work 開新專案」「新案子」「建立專案」時使用。
metadata:
  version: "0.2.0"
  status: "draft"
---

> 草稿：這個技能還沒有經過作者確認。

用完會得到：一個已登記的專案——`workspace.json` 有它、`docs/projects/<代號>/` 有四份文件、`work/<代號>/` 有三層資料夾、`.gitignore` 有它的一段；看板的專案選單、`ws.py status`、`ws.py new plan` 都認得它。

## 何時使用

- 使用者說「開新專案」「新建專案」「在 work 開新專案」「新案子」「建立專案」，不論有沒有說「完整」「登記」。
- 使用者貼了 repo 外的檔案路徑、被問之後選「開新專案」。
- 不要用在：
  - 在現有專案裡開新的工作（開計畫用 `ws.py new plan`，小任務直接做）。
  - 把檔案存進現有專案（`ws.py file <專案> <檔案>`）。
  - 以前建的、只有資料夾沒登記的專案要補登記（照 DEVELOPMENT「僅工作資料夾專案什麼時候要登記」，可能要改資料夾名稱，腳本會擋下來）。

## 開始前需要

- Python 3（只用標準庫），在 repo 根目錄執行。
- 兩樣只有使用者能決定的事：代號、標題。

## 規則

1. **新建專案一律登記。** 不再只建三個資料夾。
2. **代號一律用英文**：小寫、數字、連字號（例如河濱公園 → `riverside-park`）。使用者只給中文名時，agent 提一個英文代號，**先講出來再用**；中文名當標題。〔DEVELOPMENT 說法對照；AGENTS「自己推出來的先講再用」〕
3. **模式不用問**：專案不分模式，一律登記全部（`drawing`、`animation`），腳本不給 `--mode` 就是全部。只有使用者自己指定模式時才加 `--mode`。
4. 代號和標題都清楚就直接建，不再確認一次。〔AGENTS「只有一種讀法就直接做」〕
5. 使用者給了檔案路徑，就是這個專案的輸入：用 `--file` 複製進 `raw/<類型>/`，原檔不動、不覆寫。路徑是資料夾、不存在、或有好幾個可能的檔案時先問要放哪些。〔DEVELOPMENT「開新專案時給了檔案路徑」〕
6. 一個案子一個專案。腳本回報已經有同名的專案或資料夾時停下來告訴使用者，不改用別的代號硬建。〔AGENTS〕
7. 不自動開計畫、不自動填 PROJECT 的事實。PROJECT 的「待確認」只在影響工作時補問。〔`ws.py new project` 的範本〕
8. 建好之後照 DEVELOPMENT「Git」commit（訊息 `<代號>：建立專案`），不 push；使用者說要推才 push。〔AGENTS「不自動 push」〕

## 步驟

1. 從使用者的話取得代號和標題（規則 2）。缺的一次問完。
2. 先試跑，看檢查有沒有過：

       python skills/ops-007-new-project/scripts/new_project.py <代號> --title "標題" [--file <路徑> ...] --dry-run

   退出碼 2 表示檢查沒過，把原因講給使用者。
3. 拿掉 `--dry-run` 正式建立。腳本會：登記 `workspace.json` → 建 `docs/projects/<代號>/` 和 `work/<代號>/` → 在 `.gitignore` 加一段 → 複製檔案進 `raw/` 並印出 SHA256 → 讀回確認。
4. `python scripts/ws.py check`，0 個錯誤。
5. commit（規則 8）：只加這次的檔案——`workspace.json`、`.gitignore`、`docs/projects/<代號>/`、`work/<代號>/`。
6. 回報：代號、標題、兩個資料夾的位置、複製了哪些檔案和 SHA256、PROJECT 裡還待確認的項目。

## 怎麼確認做對了

- 腳本最後一行是「完成：專案 … 已建立並登記」。
- `python scripts/ws.py status` 列出這個專案；`python scripts/ws.py board open` 的專案選單有它。
- `git status --short work/<代號>` 只列 `.py`、`.json`、`.csv`、`.gitkeep`。
- `scripts/test_new_project.py` 通過（只測檢查和 `.gitignore` 的段落，不會真的建專案）。驗收題在 `tests.md`。

## 限制

- 建錯了沒有還原的指令：要刪專案得刪 `workspace.json` 的那一筆、兩個資料夾和 `.gitignore` 的那一段，刪除由使用者決定。
- 不處理舊的僅工作資料夾專案的補登記和改名。
- 專案的狀態固定寫「進行中」；結案時改 `workspace.json` 的 `status`。
