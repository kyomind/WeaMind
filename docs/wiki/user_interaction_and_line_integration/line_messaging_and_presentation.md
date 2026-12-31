# LINE 訊息傳送與天氣呈現

使用者輸入地名後，可能收到一份預報、一排同名地點按鈕，或一則修正輸入的提示。`app/line/weather_presentation.py` 依查詢結果決定回覆內容，`app/line/messaging.py` 則把內容轉成 LINE 訊息，回報這次傳送是否成功。兩者透過 `ReplyRecipe` 交接，讓開發者能分開測試文案、按鈕與網路傳送。

## 系統位置與資料流

在[使用者互動與 LINE 整合](../user_interaction_and_line_integration.md)中，事件處理函式保留 `reply_token`，天氣工作流程只提供查詢資料。直到呼叫 `ReplyMessenger.reply`，回覆內容才會與這次事件的權杖配對。

```mermaid
flowchart TD
    S["service.py 處理事件"] -->|文字或分享位置| W["天氣查詢工作流程"]
    S -->|選單操作| P["postback.py 執行操作"]
    P -->|住家或公司| W
    W -->|回傳 WeatherQueryResult 給呼叫端| R["呼叫端補上 QueryKind"]
    R --> F["build_weather_reply 選擇內容"]
    F --> M["ReplyRecipe 回覆描述"]
    P -->|要求分享位置或列出最近查詢| M
    M -->|交回事件處理函式| A["ReplyMessenger.reply"]
    S -->|提供 reply_token| A
    A --> B["LineSdkReplyMessenger 建立請求"]
    B --> L["LINE Messaging API"]
    B -->|回傳 SendResult| E["事件處理函式判定 EventOutcome"]
```

[天氣預報與地點解析](../weather_and_user_domain_services/weather_forecasting_and_location_resolution.md)負責解析地點與讀取預報。`build_weather_reply(result, kind)` 只讀取已脫離 ORM 的資料，不查資料庫，也不呼叫 LINE。正式環境由 `app/line/service.py` 以 `settings.LINE_CHANNEL_ACCESS_TOKEN` 建立 `production_reply_messenger`，再透過 `ReplyMessenger` 介面傳給處理函式。SDK 相依套件在 `pyproject.toml` 中宣告為 `line-bot-sdk>=3.17.1`。

## 從查詢結果決定回覆

`WeatherQueryResult` 描述查詢結果，`QueryKind` 補充使用者從哪個入口發起查詢。`handle_message_event` 傳入 `TEXT`，`handle_location_message_event` 傳入 `SHARED_LOCATION`，`execute_postback` 則依預設地點傳入 `PRESET_HOME` 或 `PRESET_OFFICE`。目前只有 `PRESET_NOT_SET` 的文案需要區分入口。

| `QueryOutcome` | 使用者收到的內容 |
| --- | --- |
| `INVALID_INPUT` | 依 `InvalidInputReason` 提示輸入不能為空（`EMPTY`）、地名須為 2 到 7 個字（`INVALID_LENGTH`）或須使用中文（`NON_CHINESE`）。原因為 `None` 時顯示「輸入格式不正確」。 |
| `LOCATION_NOT_FOUND` | 引用 `query_text` 並舉例說明二級行政區名稱。查詢文字為空或缺漏時改用「輸入的地名」。 |
| `OUTSIDE_TAIWAN` | 說明目前僅支援台灣地區。 |
| `PRESET_NOT_SET` | 住家或公司查詢會引導使用者點選「設定地點」。其他入口顯示「尚未設定地點」。這則純文字本身不附按鈕。 |
| `TOO_MANY_LOCATIONS` | 請使用者輸入更具體的地名。 |
| `MULTIPLE_LOCATIONS` | 顯示「找到多個符合的地點，請選擇：」。只有 2 或 3 筆候選地點時才附上按鈕。 |
| `NO_WEATHER` | 有唯一地點時，列出地點全名並提示目前無法取得天氣資料。 |
| `FORECAST` | 有唯一地點與非空預報時，顯示分時預報。 |

### 同名地點如何接續查詢

`_multiple_locations_recipe` 保留候選順序，將每個 `ResolvedLocation.full_name` 同時用作按鈕標籤與送出的文字。使用者點選後會發出一則新的文字訊息，走一般地名查詢流程。

```mermaid
sequenceDiagram
    participant U as 使用者
    participant S as 事件處理函式
    participant W as 天氣查詢工作流程
    participant F as 天氣呈現層
    participant M as LINE 回覆介面
    U->>S: 輸入地名
    S->>W: 查詢地名
    W-->>S: 回傳 MULTIPLE_LOCATIONS 與候選地點
    S->>F: 呼叫 build_weather_reply(result, QueryKind.TEXT)
    alt 有 2 或 3 個候選地點
        F-->>S: 回傳 MessageChoicesRecipe
        S->>M: 使用本次事件的權杖傳送選項
        M-->>U: 顯示地點全名按鈕
        U->>S: 點選按鈕，以地點全名發起新事件
    else 其他數量
        F-->>S: 回傳 TextRecipe
        S->>M: 傳送相同提示文字
        M-->>U: 只顯示提示，不附按鈕
    end
```

**候選數量與查詢狀態要分開看。** 即使 `MULTIPLE_LOCATIONS` 帶有 4 筆資料，呈現層仍保留原本的選擇提示，不會截取前 3 筆，也不會自行改成 `TOO_MANY_LOCATIONS` 的文案。這項上限只適用於同名地點。

### 預報資料檢查與排版

處理完輸入、地點與預設值等分支後，`_reply_text` 先檢查 `selected_location`。只有 `locations` 恰好包含一筆資料時，這個屬性才會回傳地點。

```mermaid
flowchart TD
    A["進入預報相關分支"] --> B{"是否有唯一地點？"}
    B -->|否| C["顯示系統忙碌提示"]
    B -->|是| D{"結果為 NO_WEATHER 或預報為空？"}
    D -->|是| E["顯示地點全名與暫無資料提示"]
    D -->|否| F["_format_forecast 排版分時預報"]
    C --> G["回傳 TextRecipe"]
    E --> G
    F --> G
```

`_format_forecast` 依原始順序取前 8 筆 `ForecastData`。標題與預報之間、預報與更新時間之間各空一行。若有第 5 筆，第 4 筆之後會再空一行。以下範例顯示兩個時段，第二個時段缺少天氣圖示、最高溫與降雨機率。

```text
🗺️ 臺北市信義區

☀️ 09-12 🌡️28°💧10%
⛅ 12-15 🌡️無資料💧0%

01/01 08:30 更新
```

- **時間**採用 `replace(tzinfo=UTC).astimezone(taiwan_tz)`，先把輸入時刻視為 UTC，再轉成 UTC+8。起訖只顯示兩位數小時，更新時間取第一筆的 `fetched_at`。若上游改傳已換算的台灣時間，這裡會再次加上 8 小時。
- **氣象欄位**使用 `weather_emoji`、`max_temperature` 與 `precipitation_probability`。圖示缺漏時用 ⛅，最高溫為 `None` 時顯示「無資料」，實際零度仍顯示 `0°`。降雨機率缺漏與實際為零都顯示 `0%`。

## 回覆描述與 SDK 對應

`ReplyRecipe` 是以下三種類型的聯集。三者及 `MessageChoice` 都採用 `@dataclass(frozen=True, slots=True)`，建立後不能重新指派欄位。

| 回覆描述 | 用途 | `TextMessage.quickReply` |
| --- | --- | --- |
| `TextRecipe(text)` | 純文字預報、提示或錯誤訊息 | `None` |
| `MessageChoicesRecipe(text, choices)` | 同名地點或最近查詢 | 每個 `MessageChoice(label, text)` 對應一個 `MessageAction`，分別指定顯示標籤與點選後送出的文字。 |
| `LocationRequestRecipe(text, label)` | 選單要求使用者分享目前位置 | 一個 `LocationAction(label=recipe.label)`。使用者分享後，位置訊息由另一個事件處理。 |

`MessageChoicesRecipe.text` 是按鈕上方的說明，`MessageChoice.text` 才是點選後送出的內容。最近查詢也會重用這個結構，資料來源見[使用者管理與查詢紀錄](../weather_and_user_domain_services/user_management_and_query_history.md)。

建立物件時，必填的 `text` 與 `label` 不得為空或全是空白，檢查不會修剪原文。`choices` 的型別為 `tuple[MessageChoice, ...]`，數量須為 **1 至 13**。違反這些檢查會立即拋出 `ValueError`，此時尚未進入傳送流程。

## 一次回覆的生命週期

`ReplyMessenger` 是 `Protocol`，只要求實作 `reply(reply_token: str | None, recipe: ReplyRecipe) -> SendResult`。測試可以注入替身，記錄收到的回覆描述並指定傳送結果。

1. `LineSdkReplyMessenger` 初始化時驗證頻道存取權杖並保存 `Configuration`。空值或全空白字串會觸發 `ValueError`。
2. 每次呼叫 `reply` 時，若事件的 `reply_token` 為 `None` 或空字串，直接回傳失敗結果，不建立 SDK 用戶端。
3. `_build_request` 建立 `ReplyMessageRequest`，其中 `replyToken` 來自事件，`messages` 只含一個 `TextMessage`，`quoteToken=None`，`notificationDisabled=False`。所有按鈕都放在同一則訊息的 `QuickReply` 內，每個 `QuickReplyItem` 使用 `type="action"` 與 `imageUrl=None`。
4. 每次回覆都以 `with ApiClient(self._configuration)` 建立並關閉用戶端，呼叫一次 `MessagingApi(api_client).reply_message(request)`。回覆權杖只能使用一次，因此介面卡遇到失敗時不重試。

### 傳送結果與故障判讀

`SendResult.sent()` 代表 `success=True` 且 `error_category=None`。`SendResult.failed(category)` 代表 `success=False` 且必須提供 `SendErrorCategory`。若兩欄互相矛盾，建構時會拋出 `ValueError`。

| 失敗條件 | `SendErrorCategory` | 分類值 |
| --- | --- | --- |
| 缺少回覆權杖，或 `ApiException.status` 為 400 | `INVALID_REQUEST` | `invalid_request` |
| 401 或 403 | `AUTHENTICATION` | `authentication` |
| 429 | `RATE_LIMITED` | `rate_limited` |
| 其他 `ApiException`，含狀態碼為 `None` | `LINE_API` | `line_api` |
| `urllib3.exceptions.HTTPError` 或 `OSError` | `TRANSPORT` | `transport` |
| 建立請求、使用或關閉用戶端期間的其他 `Exception` | `INTERNAL` | `internal` |

排查 `INVALID_REQUEST` 時，先看警告日誌。缺少權杖會記錄 `Cannot send LINE reply without a reply token`，API 拒絕請求則記錄 `LINE reply rejected by API`，並附上 `category` 和 `status_code`。傳輸與內部例外會記錄堆疊資訊。

正常回覆路徑由 `EventOutcome.from_reply` 將傳送成功映射為 `SUCCESS`，失敗映射為 `REPLY_ERROR`。例如，查無天氣但成功送出提示，事件仍算成功。反過來，若查詢處理拋出例外，即使成功送出備援訊息，處理函式仍可回報 `HANDLER_ERROR`。完整事件流程見 [LINE Webhook 與事件處理](line_webhook_and_event_processing.md)。

## 維護與測試

- 修改查詢文案、候選數量或時間格式時，對照 `tests/line/test_weather_presentation.py`，直接檢查 `build_weather_reply` 的回傳類型與文字。
- 修改按鈕、請求欄位或錯誤分類時，對照 `tests/line/test_messaging.py`，檢查 SDK 收到的請求及呼叫端取得的 `SendResult`。新增回覆類型時，需同步更新 `ReplyRecipe` 與 `_build_request`，避免新類型只送出文字。
