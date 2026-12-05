# 3D 場景與影片製作

實際製片值讀 PROJECT 及本次 specs；既有空 Composition 與 skill 建議值不可混稱已核准規格。

## 製作階段

| 階段 | 工作／輸出 | 完成條件 |
|---|---|---|
| A1 模型盤點 | 來源、圖層規則與單位記 specs；工作檔存 working/<日期_內容>/3dm/ | 範圍、group 衝突與必要資訊已確認 |
| A2 編號審核 | Rhino 標註、draft 與核准證據 | 使用者明確確認當版順序 |
| A3 交換資料 | working/<日期_內容>/data/ 同修訂 JSON／GLB | fingerprint、GUID、bounds、組內姿態通過 |
| A4 場景與運鏡 | 動畫程式（working/app/<名稱>/）的 src/ 場景與本地素材 | 單元剛性、風格、取景與載入通過 |
| A5 渲染驗收 | 動畫程式的 out/ 測試片；正式影片放 output/<日期_內容>/ | 資料檢查、代表幀、短片與影片規格通過 |
| A6 使用者交付 | output/<日期_內容>/ 及專案 LOG 的「交付」表 | 使用者接受；此前待審查 |

每階段依 DEVELOPMENT 的 tasks 存檔表保存；不把來源未存的 GUI 狀態當存檔。

## 場景與時間

依自己技能裡的場景模板建立場景，整合前查既有 src，不直接覆寫。註冊 Composition，依最大 `animationStep`（舊資料回退 `order`）與步長計算時長，保留尾段觀賞時間；共享 step 的單元同時進場但仍保有獨立節點與 GUID。
所有動畫以 useCurrentFrame 的絕對幀數計算；禁止累積 delta、未固定隨機值與即時物理作為渲染時序。任意跳格或倒播需得到相同姿態。
同單元成員共父節點移動；最終落位等於原模型。入場方向與路徑是視覺表達，不宣稱吊裝模擬。
JSON、GLB、HDRI、貼圖必須納入 Remotion 載入等待，失敗取消渲染並回報，不能輸出缺件或空白片。

## 畫面、運鏡與 Blender

提供 orbit、zoom-in、zoom-out；依 bounds、長寬比、構件入場範圍設定 target、距離、near／far，檢查遮擋與裁切。
防摩爾紋（z-fighting）不得移動物件：near／far 每幀依鏡頭到「含入場範圍的 bounds 球」距離收緊（near≈距離−半徑、far≈距離＋半徑），禁止固定 size/1000～size×30 這類寬範圍；貼齊共面構件以材料類別 `polygonOffset` 定繪製優先，量級 ±1（factor＝units）；哪一類材料往前、哪一類往後、哪一類保持 0，依專案的材料類別定，記在 PROJECT。`polygonOffset` 與 `logarithmicDepthBuffer` 不可並用（後者寫 gl_FragDepth 使偏移失效）。分件接縫的像素裂縫屬網格接縫，不靠深度設定處理，需要時另加邊線。審查用顏色覆寫只放場景層，不改 Rhino、GLB／JSON。
背景由使用者選白底、純色、特殊背景或 HDRI；HDRI 區分 environment 照明與可見 background，記來源／授權並本地化，不能依賴渲染時臨時下載。
各種材料依需求設材質、貼圖尺度、色彩空間、法線、粗糙度、燈光與陰影；未完成前不宣稱寫實材質。基礎模板不自帶完整 HDRI 或陰影系統。
Blender 選用於材質／網格改善，只操作副本，保留 GUID 或完整可驗證對照，禁止跨單元合併；重置原點或變換需補償並驗終態。

## 渲染

順序審查以 Remotion Studio（`npm run dev`）網頁預覽為準；使用者未明確要求前不輸出 MP4，自檢可用 `remotion still` 單幀存暫存區。
npm run build 僅產生 bundle。實際影片前先核對本機 Remotion CLI help 及 Composition ID，再做代表幀與短片，通過後渲染正式影片。記 CLI／瀏覽器／GPU入口、codec、像素尺寸、fps、幀數、時長與檔案 SHA256。
失敗先定位載入、記憶體、WebGL 或資料問題，不以降低規格冒充原條件通過。
