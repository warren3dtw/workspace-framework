# 角色

角色是「做某一種工作時要照著做的說明」。Claude Code 和 Codex 讀同一份：Claude Code 可以用 `.claude/agents/` 的同名入口委派給子 agent；Codex 直接讀這裡的檔案照做。

| 角色 | 用途 |
|---|---|
| [acceptance-reviewer](acceptance-reviewer.md) | 依 specs 與共用的 TESTING 唯讀審查驗收證據，列出缺口與待確認事項。 |
| [animation-reviewer](animation-reviewer.md) | 唯讀審查組裝單元、逐格時序、運鏡與畫面驗收證據。 |
| [doc-maintainer](doc-maintainer.md) | 根據已查證的任務結果維護專案的文件，整理待確認事項與交接。 |
| [experience-curator](experience-curator.md) | 定期把各專案的經驗整合回 `skills/` 的技能、流程規則和知識庫的筆記（排程用）。 |

建立角色不代表自動委派。Rhino 寫入和動畫製作由主流程負責，避免多個 agent 同時修改作用中的文件；角色不能取代使用者的核准。
