# LINE Webhook 與事件處理

WeaMind 透過 `POST /line/webhook` 接收 LINE 事件。一次請求可以包含多個事件，路由會先驗證簽章並回覆收件確認，背景工作再依序處理每個事件。**HTTP 200 只表示請求已受理**。要確認某次查詢是否完成、回覆是否送出，還要看事件處理結果與日誌。

## 模組架構與依賴

[使用者互動與 LINE 整合](../user_interaction_and_line_integration.md)涵蓋使用者入口、事件處理與訊息呈現。本頁聚焦在事件從 HTTP 請求進入系統，到處理函式回傳 `EventOutcome` 的過程。

```mermaid
flowchart TD
    L["LINE 平台"] -->|傳入請求| R["router.py 驗證並記錄收件"]
    R -->|排入背景工作| S["service.py 逐一處理事件"]
    S --> D["sdk_dispatch.py 解析與選擇回呼"]
    D --> H["service.py 事件處理函式"]
    H --> P["postback.py 準備與執行選單操作"]
    H --> K["ProcessingLockService 檢查操作頻率"]
    H --> W["天氣查詢流程"]
    P --> W
    H --> U["使用者服務"]
    P --> U
    H -->|傳入回覆內容| M["ReplyMessenger 傳送訊息"]
    M -->|回覆使用者| L
    R -->|收件數| T["metrics.py 記錄指標"]
    S -->|處理結果與耗時| T
```

`app/line/__init__.py` 僅說明套件用途。載入 `app/line/service.py` 時，模組以 `LINE_CHANNEL_SECRET` 建立 `WebhookHandler`，交由 `LineSdkWebhookDispatcher` 封裝，並以 `LINE_CHANNEL_ACCESS_TOKEN` 建立共用的 `LineSdkReplyMessenger`。需要回覆的 SDK 回呼只接收事件，再把事件與傳送器一起交給核心處理函式。測試時可直接傳入符合 `ReplyMessenger` 介面的替代實作。

## 從接收請求到背景分派

`app/main.py` 掛載 `app/line/router.py` 的路由。`line_webhook` 讀取一次原始位元組，先驗證簽章，再解碼為 UTF-8。下圖以一批事件中的文字查詢為例。

```mermaid
sequenceDiagram
    participant L as LINE 平台
    participant R as Webhook 路由
    participant B as 背景工作
    participant D as SDK 分派器
    participant H as 文字事件處理函式
    participant M as 訊息傳送器
    L->>R: 送出請求本文與 X-Line-Signature
    R->>R: 檢查內容類型、驗證簽章、解碼並累計收件數
    R->>B: 登記本文、簽章與事件類型清單
    R-->>L: 回傳 HTTP 200 與 {"message":"OK"}
    B->>D: 以原簽章再次驗證並解析整批事件
    D-->>B: 回傳 ParsedWebhookPayload
    B->>D: 分派其中一筆文字事件
    D->>H: 呼叫已註冊的文字回呼
    H->>H: 查詢天氣並建立回覆內容
    H->>M: 傳入 reply_token 與 ReplyRecipe
    M->>L: 呼叫回覆 API
    M-->>H: 回傳 SendResult
    H-->>D: 回傳 EventOutcome
    D-->>B: 保留處理結果
    B->>B: 記錄結果與耗時，再處理下一筆
```

### 同步驗證與失敗回應

| 檢查項目 | 實作與結果 |
| --- | --- |
| `X-Line-Signature` | 必填標頭。缺少時由 FastAPI 在進入路由函式前攔下，預設回傳 HTTP 422。 |
| `Content-Type` | 值必須以 `application/json` 開頭，否則回傳 HTTP 400 與 `Invalid content type`。 |
| 計算簽章 | 使用 `settings.LINE_CHANNEL_SECRET` 對原始本文計算 HMAC-SHA256，再以 Base64 編碼。計算發生例外時回傳 HTTP 400 與 `Signature verification error`。 |
| 比對簽章 | 以 `hmac.compare_digest` 比對標頭值。不符時回傳 HTTP 400 與 `Invalid signature`。 |

上述失敗都發生在記錄收件數之前。重現簽章問題時應保留原始本文，重新序列化 JSON 可能改變空白或欄位順序，導致簽章不同。

路由使用 `extract_event_types_from_body` 做初步分類。若 JSON 語法有誤，會以 `unknown` 計數，仍可排入背景工作。若本文無法解碼為 UTF-8，或 JSON 最外層是陣列等沒有 `get` 方法的值，則可能在排程前拋出例外。這兩種情況沒有專用的 HTTP 400 處理。

### SDK 如何找到回呼

`process_webhook_events` 呼叫 `webhook_dispatcher.parse`，由 SDK 的 `parser.parse(body_text, signature, as_payload=True)` 驗證並解析本文。`ParsedWebhookPayload` 只要求 `events` 與可為空值的 `destination`。目前分派依據是事件與訊息的類別，未使用 `destination` 選擇處理函式。

1. 遇到 `MessageEvent`，先以事件類別和訊息內容類別查找專用回呼。
2. 若找不到，或事件屬於其他類別，改以事件類別查找。
3. 仍找不到時使用預設回呼。若連預設回呼都沒有，分派器直接回傳 `SKIPPED`。

SDK 的呼叫輔助函式會捨棄回傳值，因此分派器直接呼叫找到的回呼，並檢查結果是否為 `EventOutcome`。回傳 `None` 或一般字串會觸發 `TypeError`。`app/line/sdk_dispatch.py` 使用 SDK 私有成員 `_WebhookHandler__get_handler_key`、`_handlers` 與 `_default`。升級 [pyproject.toml](../../../pyproject.toml) 宣告的 `line-bot-sdk` 時，應驗證上述查找順序和回傳值。

## 各事件需要的資料與副作用

| 事件與處理函式 | 必要資料 | 行為與結果 |
| --- | --- | --- |
| 文字訊息 `handle_message_event` | `reply_token`、`TextMessageContent` | 呼叫 `query_text(message.text, user_id)`，以 `QueryKind.TEXT` 建立回覆。 |
| 位置訊息 `handle_location_message_event` | `reply_token`、`LocationMessageContent` | 呼叫 `query_shared_location(lat, lon, address, user_id)`，以 `QueryKind.SHARED_LOCATION` 建立回覆。地址可省略。 |
| 加入好友 `handle_follow_event` | `user_id` | 呼叫 `create_user_if_not_exists` 建立或重新啟用使用者。結束資料庫工作階段後，有 `reply_token` 才傳送歡迎訊息，沒有時直接回傳 `SUCCESS`。 |
| 取消追蹤 `handle_unfollow_event` | `user_id` | 呼叫 `deactivate_user`，不傳送回覆。查無使用者時記錄警告，仍回傳 `SUCCESS`。 |
| 選單回傳事件 `handle_postback_event` | `reply_token`、`user_id` | 解析 `event.postback.data`，依操作決定是否取得處理鎖，再產生回覆。 |
| 其他事件 `handle_default_event` | 無 | 記錄未處理的事件，回傳 `SKIPPED`。 |

缺少表列必要資料時，處理函式回傳 `HANDLER_ERROR`。文字與位置查詢允許 `user_id` 為 `None`。兩者都把查詢結果交給 `build_weather_reply`，因此即使使用者輸入無法辨識，只要提示訊息成功送出，事件仍可計為成功。

地點解析與預報資料的規則見[天氣預報與地點解析](../weather_and_user_domain_services/weather_forecasting_and_location_resolution.md)。使用者狀態與歷史紀錄見[使用者管理與查詢紀錄](../weather_and_user_domain_services/user_management_and_query_history.md)。回覆內容如何轉成 LINE 訊息見[LINE 訊息傳送與呈現](line_messaging_and_presentation.md)。

## 選單操作與處理鎖

`app/line/postback.py` 把解析和執行分開。`prepare_postback` 使用 `parse_qs` 忽略空值，重複鍵只取第一個非空值。空字串或解析例外會得到空字典。產生的 `PostbackPlan` 是不可變物件，包含操作 `action`、是否需要鎖 `requires_lock`，以及取鎖失敗時的回覆 `lock_denied_recipe`。

| 回傳資料 | 操作類別 | 需要鎖 | `execute_postback` 的行為 |
| --- | --- | --- | --- |
| `action=weather&type=home` 或 `action=weather&type=office` | `PresetWeatherAction` | 是 | 呼叫 `query_preset`，依住家或公司選用 `QueryKind.PRESET_HOME` 或 `QueryKind.PRESET_OFFICE`。 |
| `action=weather&type=current` | `CurrentWeatherAction` | 否 | 以 `LocationRequestRecipe` 提示使用者開啟地圖。等下一次收到位置訊息才查詢天氣。 |
| `action=settings&type=location` | `LocationSettingsAction` | 否 | 回覆 `{settings.BASE_URL}/static/liff/location/index.html`，由 [LIFF 地點設定前端](liff_location_settings_frontend.md)接手。 |
| `action=recent_queries` | `RecentQueriesAction` | 是 | 取得使用者，必要時建立帳號。讀取最多五筆地點全名，關閉資料庫工作階段後建立選項。沒有紀錄時回覆文字提示。 |
| 其他或不完整資料 | `InvalidAction` | 否 | 依序區分未知的地點類型、設定類型或操作，回傳解析時準備的提示。 |

最近查詢的每個 `MessageChoice` 都以地點全名作為顯示標籤與送出文字。使用者點選後，下一筆事件會走文字查詢流程。選單按鈕的配置見 [LINE Bot 維運](line_bot_operations.md)。

```mermaid
flowchart TD
    A["取得 PostBack 事件"] --> B{"具備回覆權杖與使用者識別碼？"}
    B -->|否| C["回傳 HANDLER_ERROR"]
    B -->|是| D["prepare_postback 建立操作計畫"]
    D --> E{"操作需要鎖且已啟用鎖？"}
    E -->|否| F["execute_postback 產生回覆"]
    E -->|是| G{"能建立鎖鍵？"}
    G -->|否| F
    G -->|是| H{"try_acquire_lock 允許執行？"}
    H -->|是| F
    H -->|否| I["略過操作並使用頻率過高提示"]
    I --> J["傳送回覆"]
    F --> J
    J --> K["依 SendResult 判定事件結果"]
```

`app/core/config.py` 預設啟用 `PROCESSING_LOCK_ENABLED`，`PROCESSING_LOCK_TTL_SECONDS` 預設為 1 秒。`ProcessingLockService` 以 Redis 的 `SET` 搭配 `NX` 與 `EX` 設定 `processing:user:{user_id}`，由 Redis 到期清除。若沒有可用的 Redis 用戶端，或取鎖遇到連線或 Redis 錯誤，仍允許執行。實作細節見[核心基礎設施](../shared_application_and_persistence_foundation/core_infrastructure.md)。

例如，使用者查詢住家後，在鎖到期前又點選最近查詢，兩次操作共用同一把鎖。第二次只會回覆操作過於頻繁的提示。鎖到期後，即使前一次查詢仍在執行，新操作也可以取得鎖。這個機制限制短時間內的重複操作，無法保證每個 Webhook 事件只執行一次。

## 處理結果與批次中斷

`app/line/outcome.py` 的 `EventOutcome.from_reply` 依 `SendResult.success` 判斷傳送結果。背景迴圈依下表記錄正常回傳的結果，然後繼續處理下一筆。

| 回傳值 | 判定方式 | 指標變化 |
| --- | --- | --- |
| `SUCCESS` | 預期的回覆已成功送出，或無須回覆的工作已完成 | 成功數加一 |
| `HANDLER_ERROR` | 必要資料缺漏，或處理函式已捕捉業務例外 | 錯誤數加一，標記 `handler_error` |
| `REPLY_ERROR` | 正常回覆流程取得失敗的 `SendResult` | 錯誤數加一，標記 `reply_error` |
| `SKIPPED` | 未支援或未註冊的事件 | 記錄日誌與耗時，成功數和錯誤數都不增加 |

文字與位置查詢在查詢或建立回覆時發生例外，會嘗試傳送系統忙碌提示。選單操作發生例外時，若有回覆權杖，也會嘗試傳送提示，預設地點查詢另有專用錯誤訊息。**即使錯誤提示成功送出，原事件仍記為 `HANDLER_ERROR`**。相對地，無效操作或取鎖遭拒是預期分支，提示送出成功即記為 `SUCCESS`。

若例外逸出回呼，`process_webhook_events` 會記錄該筆錯誤，在 `finally` 記錄耗時，再將例外往外拋。路由中的 `_process_webhook` 捕捉並記錄例外，已送出的 HTTP 回應不受影響。**同批剩餘事件不會繼續分派**，此處也沒有重新排程機制。

## 監控與排查

`app/main.py` 的 `GET /metrics` 呼叫 `metrics_response()`，輸出 Prometheus 預設登錄表。`app/line/metrics.py` 使用行程內的登錄表，多個工作行程的數據不會在此自動彙總。

| 指標 | 標籤 | 記錄時機 |
| --- | --- | --- |
| `line_webhook_events_total` | `event_type` | 路由通過驗證後，按本文分類清單逐項累計。 |
| `line_webhook_events_success_total` | `event_type` | 分派器回傳 `SUCCESS` 時。 |
| `line_webhook_events_error_total` | `event_type`、`error_type` | 處理或回覆失敗，或背景解析、分派拋出例外時。 |
| `line_webhook_event_duration_seconds` | `event_type` | 正常解析後逐筆計算分派耗時，包含回覆等待時間，略過或失敗的事件也會記錄。 |

路由以 `normalize_event_type` 讀取 JSON 欄位，背景工作以 `normalize_runtime_event_type` 讀取 SDK 物件屬性。兩者共用 `_label`，將文字與位置訊息分為 `message_text`、`message_location`，保留 `follow`、`unfollow`、`postback`。缺少事件類型時使用 `unknown`，其他類型使用 `default`。

排查時可先依觀察到的現象縮小範圍。

- **HTTP 400 但沒有 `signature_error`**。同步驗證失敗尚未進入計數流程。`signature_error` 對應背景解析或分派時的 `InvalidSignatureError`，其他逸出的例外則記為 `handler_error`。
- **整批事件有相同的失敗耗時**。SDK 解析整批失敗時，尚無執行期事件物件。服務會沿用路由提供的每個標籤，逐項記錄錯誤與同一段解析耗時。缺少分類清單時使用 `unknown`。解析成功時，個別事件耗時不含整批解析時間。
- **收件數高於成功數與錯誤數之和**。先檢查略過事件、尚未完成的背景工作與批次中斷日誌。另有一個邊界情況是 `{"events":[]}` 會累計一次 `unknown` 收件，若 SDK 解析出空清單，背景迴圈就沒有事件可記錄。
- **成功數增加但使用者沒看到預報**。檢查實際回覆是否為地點分享邀請、無效操作提示或操作過於頻繁提示。事件成功數無法單獨用來推算取得預報的次數。
