# Rich Menu「更多資訊」格改為台灣鄉鎮隨機介紹：構想討論

整理日期：2026-12-27

## MEMOS

- **2026-12-27 核對（已放棄）**：本構想原本要取代的六宮格右下角「更多資訊」，已於 2026-12-25（v1.5.0）改為「天氣地圖」，並移除 `action=other&type=menu`（見 [DONE-2026-12-25-weather-map-menu-rollout.md](DONE-2026-12-25-weather-map-menu-rollout.md)、`#157`–`#160`）。
- **目前進度**：鄉鎮樣本卡、資料檔與程式皆未啟動，也未建立 GitHub issue。〈背景〉中右下角為「更多資訊」的現況表與〈待辦〉第 5 項（改右下角選單）前提已失效，〈待辦〉第 7 項（`action=other&type=menu` 去留）已於 `#160` 移除。
- **Kyo 於 2026-12-27 決定放棄此構想並收尾**：原位置已由「天氣地圖」取代，實作也未啟動。下方方向、下一步與待辦都不再執行，只留作歷史。因其他 repo 有引用，保留檔名。
- **狀態**：只有構想討論，還沒寫程式、沒做內容、沒改 LINE 選單，也沒建立 GitHub issue。
- （已失效，見上）**已定方向**：把六宮格右下角的「更多資訊」換成「隨機抽一個台灣鄉鎮介紹」，卡片附「查這裡天氣」和「再抽一個」按鈕。
- **已定決策**：維持六格；內容自己準備，不即時呼叫外部 API；用 LLM 搜尋網路資料後撰寫並附來源；涵蓋全部鄉鎮，不只精選；內容以 JSON 檔放在 repo，跟著 Docker 映像部署，不用 ConfigMap。
- （已失效，見上）**下一步**：挑 5 個鄉鎮做樣本卡，熱門和冷門都要有，交給 Kyo 確認語氣、長度和格式。確認後才按縣市分批量產，最後改程式和選單。
- **主文件**：本文件。目前選單的設定與上線紀錄見 [DONE-2026-11-10-direct-map-menu-rollout.md](DONE-2026-11-10-direct-map-menu-rollout.md)。

## 背景

WeaMind 的 LINE Rich Menu 是 2×3 六宮格，設定檔在 `docs/rich_menu/rich_menu_config.json`，圖片是 `docs/rich_menu/rich_menu.png`：

| 位置 | 按鈕 | 動作 |
| --- | --- | --- |
| 上左 | 查住家 | postback `action=weather&type=home` |
| 上中 | 查公司 | postback `action=weather&type=office` |
| 上右 | 最近查過 | postback `action=recent_queries`，回最近 5 個地點的 Quick Reply |
| 下左 | 設定地點 | URI，開 LIFF `/static/liff/location/index.html` |
| 下中 | 地圖查詢 | URI `https://line.me/R/nv/location/`（v1.3.0 起） |
| 下右 | 更多資訊 | postback `action=other&type=menu`，回 3 個 URI 按鈕：CHANGELOG、README、專案介紹 |

Postback 的解析與執行在 `app/line/postback.py`（`prepare_postback()`、`execute_postback()`）。

**Kyo 的判斷**：「更多資訊」這格基本上沒有用處。三個連結偏開發者取向，點了還要再點一次並離開 LINE，卻佔掉六格裡的一格。

## 討論過程與決策

### 1. 維持六格

曾考慮拿掉這格改成五格，被否決：六格是 Rich Menu 最常見的排版。

### 2. 不必只做天氣功能

Kyo 表示使用者不多，不必嚴格守著產品定位，可以讓使用者按下去有驚喜，最好對 Kyo 自己也有用。

被否決或擱置的方向：

| 方向 | 結果與原因 |
| --- | --- |
| 一週預報 | 否決。`weather` 表只存 27 小時內的預報，要做就得開新表 |
| 雷達回波圖 | 擱置。改動小，但驚喜感不足 |
| 全台最熱、最冷排行 | 否決。`min_temperature` 和 `max_temperature` 都是整數（`app/weather/models.py:63`），三百多個鄉鎮很容易同分 |
| 天氣扭蛋（隨機鄉鎮天氣） | 演變成目前的鄉鎮介紹方案 |
| 隨機部落格文章 | 否決。文章太長，一般人和 Kyo 自己的興趣都有限；但「隨機抽一張卡」的機制被認為有潛力 |
| BIP 內容 | 否決。主軸是 DevOps，一般使用者沒興趣 |
| 學習方法小卡 | Kyo 提出，對他有用，列為備選 |
| 世界城市介紹 | Kyo 提出，好玩但要打外部 API，延遲和穩定性都不確定 |
| 思考模型、認知偏誤、防災、天氣冷知識、反思提問、健康習慣 | 列為備選，尚未採用 |

### 3. 內容自己準備，不即時呼叫外部 API

外部 API 會帶來延遲和不確定性，LINE 的 reply token 也有時限。只要內容在 100 則上下，任何方向都能用 LLM 事先準備好。Kyo 的結論是：**用什麼方向才有用，才是最值得討論的問題**。

討論中提出的內容判斷標準：一張卡就講完、看完能做點什麼、不會過時、能查證、對 Kyo 也有用。

### 4. 選定台灣鄉鎮介紹

Kyo 自己也想過這個方向，認為它跟 WeaMind 完全對得上：

- `location` 表（`app/weather/models.py`）已經有 `geocode`、`county`、`district` 和 `full_name`。
- 「查這裡天氣」按鈕用 message action 送出 `full_name`，就會走現有的地名文字查詢，跟「最近查過」的 `MessageChoice(label=name, text=name)` 做法相同，天氣部分幾乎不用寫新程式。
- 加上「再抽一個」按鈕，使用者可以連續抽。

### 5. 全做，用 LLM 搜尋撰寫

原本建議先精選 100 個鄉鎮，Kyo 改為**全部都做**：冷門鄉鎮不是問題，因為 LLM 可以上網搜尋，不必全憑記憶。全做也讓每個人都可能抽到自己的家鄉。

- 每張卡都附來源網址，放在 `sources` 欄位（不一定顯示給使用者），方便日後抽查與更正。
- 按縣市分批產出，大約 22 批；每批由 Kyo 抽查後再繼續。
- 鄉鎮總數一般認為是 368 個，但還沒用 `location` 表核實，量產前要先查。

### 6. 存成 JSON 並放進映像，不用 ConfigMap

- `Dockerfile` 會 `COPY . /code`，`.dockerignore` 沒排除 `app/`，所以 repo 裡的 JSON 會進映像。`static/` 也是這樣進到 Pod 的（`app/main.py:85`）。
- 建議路徑：`app/line/data/` 底下，例如 `township_cards.json`。程式用 `Path(__file__).parent` 定位，啟動時讀一次並放在記憶體裡。
- 不用 ConfigMap 的原因：ConfigMap 適合放隨環境改變的設定，卡片是各環境都相同、跟程式結構綁在一起的應用內容，放在同一個 repo 才能一起演進，也能用 pytest 驗證。改 ConfigMap 仍要重啟 Pod，而且有 1 MiB 上限。
- 更新流程跟現在發版一樣：改 JSON → 發版 → 自動產生 `weamind-infra` 的映像版本 PR → 合併後部署。

## 卡片草稿格式（未經 Kyo 確認）

```
🧭 今天帶你認識：花蓮縣富里鄉

全台知名的金針花產地，每年 8–9 月六十石山整片橘紅花海。
池上米的鄰居，稻米品質同樣出色。

👉 適合：夏末賞花、慢遊花東縱谷

[查富里天氣]  [再抽一個]
```

JSON 欄位初步構想：`geocode`（對應 `location` 表）、`title`、`body`、`tip`、`sources`。等樣本卡確認後再定案。

## 待辦

1. 製作 5 張樣本卡，熱門和冷門都要有，用搜尋撰寫並附來源，交給 Kyo 確認。
2. 從 `location` 表確認實際鄉鎮數，並列出鄉鎮清單作為量產依據。
3. 按縣市分批量產；每批由 Kyo 抽查。
4. 程式實作：
   - 在 `app/line/postback.py` 加新動作，例如 `action=township&type=random`。
   - 讀 JSON、隨機抽卡，回覆「查這裡天氣」和「再抽一個」兩個按鈕。
   - 加測試：每張卡的 `geocode` 都存在、欄位完整、長度符合 LINE 訊息限制。
5. 新增選單：更換圖示（例如羅盤或骰子）和名稱（未定，例如「探索鄉鎮」），重繪 `rich_menu.png`，建立新選單後切換預設。做法比照 v1.3.0 地圖入口的上線紀錄，並保留舊選單 ID 以便回復。
6. 決定原本三個連結（CHANGELOG、README、專案介紹）移到哪裡，候選有官方帳號主頁、歡迎訊息，或輸入關鍵字時回覆。
7. 舊的 `action=other&type=menu` 處理是否保留，等新選單上線後再決定。

GitHub issue：尚未建立。

## 延伸與參考

- 「事先準備內容、隨機抽卡」的機制可以用在其他主題，例如學習方法、思考模型、認知偏誤或防災知識。日後想加第二個卡池，可以沿用同一套 JSON 加 postback 的做法。
- 世界城市介紹如果要做，同樣應該先寫成靜態內容，不即時呼叫 API；代價是沒有即時天氣。
