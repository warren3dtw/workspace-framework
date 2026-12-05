# 組裝、審核與交換資料

框架不附組裝動畫的技能；實作（盤點、編號、匯出的腳本和資料契約）放在自己建立的技能裡（`python scripts/ws.py new skill`），不在 docs 複製程式碼。這份只寫要遵守的規則。

## 單元與排序

圖層完整路徑提供分區／樓層／類別，先查實際路徑結構，確認區、樓層及類別的優先級後展開精確 layerOrder。
所有普通 Rhino group 都是組裝單元，無需命名前綴；未分組各自獨立。跨類別的構件允許共一單元。重疊群組、跨樓層／分區或部分成員在輸出範圍外時先釐清，不自動聯集合併或漏掉組員。
單元審查順序 `order=012`；組內零件標記 012-01、012-02 僅供識別，同時落位。動畫批次另用 `animationStep`，可讓多個單元同一步進場；不得因此合併單元、GUID 或 group。原始 GUID 保留；單元穩定 ID 不以順序號或 group index 代替。
使用者指定的類別順序優先。不同材料的接點、臨時支撐與吊裝相依不得單憑幾何相交判定；只提出疑點與建議，確認後才重排。

## 強制流程

盤點 → 草稿與編號 → Rhino 視覺／對照表 → 使用者明確核准 → 核對 fingerprint → 匯出。核准的 draft、規則及回覆證據寫本次 tasks。
GUID、幾何、group、圖層或規則改變須重審；背景／運鏡修改只重驗相應畫面。
標註放專用輔助圖層並排除輸出；不改 group 名稱或原物件名稱。

## JSON／GLB

JSON 記 fingerprint、單元 ID／order／animationStep、成員 GUID／圖層／標記及 bounds。GLB 保留單元父節點與物件子節點，extras 寫 assemblyUnitId／order／animationStep／rhinoGuid；不跨單元合併。舊資料沒有 animationStep 時，動畫回退使用 order。
Rhino 單位轉公尺、Z-up 轉 Y-up；使用世界座標 (x,z,-y)，單元父節點 identity。資料單位與方向必須一致。
核准範圍內全部物件才是完整模型；列明排除圖層。支援 Mesh／Brep／Extrusion；不支援類型停止並說明，不破壞性 explode 原文件。
目前材質僅顯示色，無完整 PBR／貼圖／UV 保證。OBJ 僅在有可靠 GUID sidecar 與分件時使用。
順序審查片可用 `meshQuality=review` 的 coarse meshing 降低 GLB 負擔，但必須維持單元、GUID、group、座標與 animationStep 對應，且不得標成正式高品質交換資料；正式交換預設 `default`。
新修訂輸出到 working/<日期_內容>/data/ 的未用版本資料夾，JSON／GLB 配套不可混修訂。供動畫使用時整組放動畫程式的 public/assembly/（例如 working/app/remotion/public/assembly/），記 SHA256 與來源；資產載入或 GUID 驗證失敗須停止。
