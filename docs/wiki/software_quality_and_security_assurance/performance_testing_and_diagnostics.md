# 效能測試與診斷

WeaMind 提供兩支可在本機獨立執行的腳本。若要評估座標解析的計算成本，使用 `scripts/performance_test.py`。若 LINE 已收到 HTTP 200，使用者卻沒收到回覆，或同一事件觸發多次查詢，使用 `docs/experiments/webhook_state_probe.py` 重現事件處理流程。

## 執行方式

在儲存庫根目錄使用 `uv` 執行。`pyproject.toml` 要求 Python 3.12 以上。兩支腳本都會間接載入 `app/core/config.py` 的 `Settings`，缺少必要設定時會在測試開始前出現 `ValidationError`。以下指令只為當次程序提供本機設定，無須正式服務憑證。

**量測座標運算**。匯入 `_distance` 時會經由 `Location` 模型載入資料庫設定，即使計時期間只讀取記憶體中的資料，仍需提供必要欄位。

```sh
BASE_URL=http://localhost DATABASE_URL=sqlite+pysqlite:///:memory: \
POSTGRES_USER=test POSTGRES_PASSWORD=test POSTGRES_HOST=localhost POSTGRES_DB=test \
LINE_CHANNEL_SECRET=test LINE_CHANNEL_ACCESS_TOKEN=test REDIS_URL='' \
uv run python scripts/performance_test.py
```

**重現 Webhook 事件**。探針會在匯入應用程式前自行設定記憶體內的 SQLite、測試用 LINE 憑證與空的 `REDIS_URL`，仍需提供 `BASE_URL`。

```sh
BASE_URL=http://localhost uv run python docs/experiments/webhook_state_probe.py
```

保留 Python 的 `assert` 檢查。使用 `-O` 或啟用 `PYTHONOPTIMIZE` 會連同寫在斷言內的部分請求一起略過，此時即使印出摘要也無法確認情境已執行。

## 元件與量測範圍

```mermaid
flowchart TD
    A["效能測試腳本"] --> B["產生 368 筆 MockLocation"]
    B --> C["逐筆呼叫正式的 _distance"]
    C --> D["統計整輪掃描耗時"]
    A --> E["在腳本內重複判斷經緯度範圍"]
    E --> F["估算單次判斷耗時"]
    G["Webhook 診斷腳本"] --> H["TestClient 送出已簽章的合成事件"]
    H --> I["實際路由與 LINE SDK 解析器"]
    I --> J["背景事件處理"]
    J --> K["依情境替換查詢、回覆或資料庫工作階段"]
    I -->|回應狀態碼| L["核對斷言並印出摘要"]
    K -->|呼叫次數與事件指標| L
```

兩支腳本共用應用程式碼，但各自控制輸入與觀測點。效能測試量測運算時間，Webhook 探針則核對指定故障下的處理結果。兩者都無法直接量出使用者從送出訊息到收到回覆的時間。

## 座標運算的效能測試

### 最近地點搜尋

`generate_mock_taiwan_locations()` 以 `MockLocation(full_name, latitude, longitude)` 表示候選地點。它將樣本複製成五組，為名稱加上 `_v1` 至 `_v5`，經緯度各偏移 −0.002 至 +0.002 度，最後取前 368 筆。這組資料用來模擬候選數量，可能包含同一行政區的多個變體。

`test_haversine_performance()` 固定以臺北車站座標 `(25.0478, 121.5170)` 查詢。樣本只建立一次，接著執行 50 輪，共呼叫 `_distance` 18,400 次。

```mermaid
flowchart LR
    A["開始計時並將最短距離設為無限大"] --> B["計算下一筆球面距離（公里）"]
    B --> C{"比目前最短距離小？"}
    C -->|是| D["更新距離與地點"]
    C -->|否| E{"還有候選地點？"}
    D --> E
    E -->|有| B
    E -->|無| F["停止計時並記錄毫秒數"]
```

每輪以 `time.perf_counter()` 計時，距離相同時保留先遇到的地點。第 1、11、21、31、41 輪會在計時結束後印出最近地點與距離。正式的 `_from_coordinates` 還會查詢資料庫、轉換座標型別，並要求最近地點在 15 公里內。這些步驟都未納入掃描計時，詳見[天氣預報與地點解析](../weather_and_user_domain_services/weather_forecasting_and_location_resolution.md)。

### 判讀統計與評級

`Average`、`Median`、`Min`、`Max` 與 `Std Dev` 分別是整輪掃描的平均值、中位數、最小值、最大值與樣本標準差，單位皆為毫秒。比較版本時，應在相同機器與 Python 版本下重跑，並對照中位數與標準差，判斷平均值是否受到少數慢速輪次影響。

| 平均每輪耗時 | 腳本評級 |
| --- | --- |
| 小於 1 毫秒 | 極佳 |
| 1 毫秒以上、未滿 5 毫秒 | 很好 |
| 5 毫秒以上、未滿 15 毫秒 | 良好 |
| 15 毫秒以上 | 警告 |

`Throughput` 以 1,000 除以平均毫秒數，估算單一程序每秒能完成幾輪掃描。它不含資料庫與網路成本，不能換算成 LINE Bot 可承受的每秒請求數。

**警告不會使腳本失敗。** 即使平均耗時達 15 毫秒，兩項測試正常結束後仍會印出固定的正面結論。判讀時以統計與評級為準。主程式捕捉到執行例外時才會印出堆疊並以狀態碼 1 結束。

### 經緯度範圍檢查

`test_taiwan_bounds_performance()` 直接執行 `21.9 <= lat <= 26.5 and 118.0 <= lon <= 122.0`，包含上下界。臺北與高雄落在矩形內，東京與馬尼拉落在矩形外。每個座標各跑 5 批，每批 100 萬次，以平均每批毫秒數除以 100 萬再乘以 1,000，得到每次判斷的微秒數。

這項數值包含迴圈成本。東京與馬尼拉在緯度條件就會被排除，因此不會執行經度比較。若修改 `app/weather/location_resolution.py` 的範圍條件，需同步核對腳本內的運算式，避免量到舊邏輯。

## Webhook 事件診斷

`main()` 建立只掛載 LINE 路由的 FastAPI 應用程式。`text_event()` 產生內容為「臺北市中正區」的文字事件，將同一識別值填入 `webhookEventId`、`replyToken` 與訊息識別碼。`send_events()` 將事件陣列與 `destination` 序列化，用測試金鑰對原始位元組計算 HMAC-SHA256，再將 Base64 編碼結果放入 `X-Line-Signature`。

下圖以回覆遭拒為例，說明為何同一請求可以同時得到 HTTP 200 與一次事件錯誤。

```mermaid
sequenceDiagram
    participant P as 本機探針
    participant C as 測試用戶端
    participant R as LINE 路由
    participant S as 背景事件處理器
    participant M as 模擬回覆器
    P->>C: 提交已簽章的文字事件
    C->>R: POST /line/webhook
    R->>R: 驗證內容與簽章，排入背景工作
    R-->>C: HTTP 200 確認接收
    R->>S: 執行背景工作，由 SDK 解析並分派事件
    S->>M: 使用模擬查詢結果嘗試回覆
    M-->>S: 回傳 SendResult.failed(SendErrorCategory.INVALID_REQUEST)
    S->>S: 呼叫 record_webhook_error
    C-->>P: 背景工作結束後取得回應
    P->>P: 核對狀態碼及成功與錯誤次數
```

路由以 HTTP 狀態碼表示請求是否已受理。探針透過 `unittest.mock.patch` 替換 `app.line.service` 使用的相依物件，直接檢查呼叫次數。表中的成功與錯誤指 `record_webhook_success` 與 `record_webhook_error` 的呼叫次數，回覆次數則指模擬回覆器收到的嘗試次數。

| 情境 | 注入條件 | 斷言與判讀 |
| --- | --- | --- |
| `reply_rejected` | 回覆器回傳 `INVALID_REQUEST` 失敗結果 | HTTP 200，成功 0 次、錯誤 1 次。回覆遭拒會計入事件錯誤。 |
| `batch_failure` | 同一請求含兩個文字事件，第一個事件回覆時拋出 `RuntimeError` | HTTP 200，`query_text` 只執行 1 次、錯誤 1 次。第二個事件未進入查詢。 |
| `follow_db_failure` | 移除文字訊息，改送 `follow` 事件，讓 `SessionLocal` 拋出例外 | HTTP 200，成功 0 次、錯誤 1 次。建立工作階段失敗仍會留下錯誤紀錄。 |
| `same_event_replay` | 回覆器回傳 `SendResult.sent()`，第二次送出同一事件時將 `isRedelivery` 改為 `True` | 兩次均為 HTTP 200，查詢與回覆各 2 次。此文字事件路徑在探針設定下會重複處理。 |

執行時可能看到 `injected reply failure` 或 `injected DB failure` 的例外堆疊。這是刻意注入的故障。請確認四個情境都印出摘要，且程序以狀態碼 0 結束。若出現 `AssertionError`，先依失敗行確認變動的是請求狀態、查詢次數、回覆嘗試或事件指標。

批次中斷與重送結果記錄的是目前限制。若日後加入逐事件隔離或去重，應重新檢視這兩項預期。重送情境未使用真實 LINE 服務，也未驗證其他事件類型的防重機制。相關設計見 [LINE Webhook 與事件處理](../user_interaction_and_line_integration/line_webhook_and_event_processing.md)及 [LINE 訊息與回覆呈現](../user_interaction_and_line_integration/line_messaging_and_presentation.md)。

## 與正式回歸測試的關係

`pyproject.toml` 將 pytest 的預設搜尋範圍設為 `tests`，檔名模式為 `test_*.py`。`.github/workflows/ci.yml` 執行 pytest 並收集 `app` 的覆蓋率，沒有直接執行這兩支腳本。因此 CI 通過無法證明效能評級或四項診斷結果維持不變。

修改事件成功與錯誤的判定時，可用下列指令核對正式回歸測試，再用探針觀察批次與重送行為。完整檢查流程見[持續整合與安全檢查](continuous_integration_and_security.md)。

```sh
uv run pytest tests/line/test_event_outcomes.py
```
