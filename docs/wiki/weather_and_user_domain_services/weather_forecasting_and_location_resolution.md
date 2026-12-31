# 天氣預報與地點解析

`app/weather` 負責找出查詢地點，並從 PostgreSQL 讀取各地最新可用的預報。LINE 使用者可以輸入地名、分享位置或選擇住家與公司。天氣地圖則透過公開 API 一次查詢整個縣市或多個行政區。兩個入口共用相同的批次與時段規則。

## 系統架構與職責

獨立執行的 `weamind-data` 定期擷取氣象資料並寫入資料庫。查詢時，WeaMind 直接讀取已入庫的資料。即使沒有可用預報，查詢流程也不會即時向外部氣象來源補抓。

```mermaid
flowchart LR
    A["LINE 事件處理"] --> B["單一地點查詢 workflow.py"]
    B -->|文字或分享位置| C["地點解析 location_resolution.py"]
    C --> D["行政區驗證 is_valid_taiwan_division"]
    C --> E["行政區 location"]
    B -->|預設地點編號| E
    B -->|讀取使用者及寫入查詢紀錄| F["User 與 UserQuery"]
    G["天氣地圖"] --> H["公開查詢 router.py"]
    H -->|縣市或完整地名| E
    B --> I["預報查詢 WeatherService"]
    H --> I
    I -->|讀取| J["預報 weather"]
    K["定期更新 weamind-data"] -->|寫入| J
    B --> L["LINE 回覆組裝"]
    H --> M["回應模型 schemas.py"]
```

- `app/line/service.py` 處理文字與分享位置，`app/line/postback.py` 處理預設地點。呼叫方式見 [LINE Webhook 與事件處理](../user_interaction_and_line_integration/line_webhook_and_event_processing.md)。
- `app/weather/workflow.py` 管理一次 LINE 天氣查詢的資料庫連線工作階段與交易，回傳不含 ORM 物件的 `WeatherQueryResult`。訊息格式見 [LINE 訊息與呈現](../user_interaction_and_line_integration/line_messaging_and_presentation.md)。
- `app/main.py` 掛載 `app/weather/router.py`。公開 API 透過 `get_session` 取得工作階段，直接選取多個地點，不讀取使用者或寫入查詢紀錄。

## LINE 如何選出地點

`app/weather/location_resolution.py` 將資料庫中的 `Location` 複製為不可變的 `ResolvedLocation(id, full_name)`。`LocationResolution` 以 `outcome` 表示解析狀態，另帶候選地點元組 `locations`、正規化文字 `normalized_text` 和無效原因 `invalid_reason`。

**解析階段的 `FORECAST` 只表示已選定一個地點。** 工作流程讀完預報後，才決定最終結果是 `FORECAST` 或 `NO_WEATHER`。兩者都保留地點，因此 `selected_location` 有值並不保證有預報。

### 文字查詢

`query_text` 呼叫 `resolve_text`，依序檢查下列條件。第一個失敗的條件決定 `INVALID_INPUT` 的 `InvalidInputReason`，此時不查詢地點表。

| 檢查順序 | 拒絕條件 | 原因 |
| --- | --- | --- |
| 1 | `strip()` 去除前後空白後為空字串 | `EMPTY` |
| 2 | 去除前後空白後少於 2 字或超過 7 字 | `INVALID_LENGTH` |
| 3 | 含有 `[\u4e00-\u9fff]` 以外的字元，包括中間的空白 | `NON_CHINESE` |

通過檢查後，將「台」替換為「臺」，再以 `Location.full_name LIKE '%地名%'` 比對，依 `full_name` 排序。例如輸入「 台北市中正區 」會用「臺北市中正區」搜尋，輸入「中正區」則可能同時命中不同縣市。

| 命中筆數 | `QueryOutcome` | 工作流程的下一步 |
| --- | --- | --- |
| 0 | `LOCATION_NOT_FOUND` | 保留搜尋文字，候選清單為空 |
| 1 | `FORECAST` | 以唯一地點的編號查詢預報 |
| 2 至 3 | `MULTIPLE_LOCATIONS` | 回傳全部候選地點，供使用者選擇 |
| 4 以上 | `TOO_MANY_LOCATIONS` | 清空候選清單，讓使用者縮小範圍 |

有效文字未能選出唯一地點時，`WeatherQueryResult.query_text` 會保留正規化後的文字。呼叫端應讀取 `outcome` 區分零筆與過多筆，兩者的 `locations` 都是空元組。

### 分享位置

`query_shared_location` 呼叫 `resolve_shared_location`。地址能對應到資料庫中的行政區時就採用該地點，即使座標指向別處，也不再檢查座標。

```mermaid
flowchart TD
    A["收到分享位置"] --> B{"地址可擷取出有效行政區嗎？"}
    B -->|是| C{"完整名稱在 location 表中有相符資料嗎？"}
    C -->|是| D["採用地址對應的地點"]
    B -->|否或未提供| E{"座標在初篩範圍內嗎？"}
    C -->|否| E
    E -->|否| F["回傳 OUTSIDE_TAIWAN"]
    E -->|是| G["計算與各個具完整座標地點的大圓距離"]
    G --> H{"最近地點距離在 15 公里以內嗎？"}
    H -->|是| I["採用最近地點"]
    H -->|否或無候選地點| F
    D --> J["依地點編號查詢預報"]
    I --> J
```

1. `_from_address` 移除第一個「台灣」、「臺灣」、「台灣省」或「臺灣省」，依序嘗試擷取六都的區、縣轄鄉鎮市區，以及基隆市、新竹市、嘉義市的區。將「台」轉為「臺」後，先以 `is_valid_taiwan_division` 驗證，再精確比對 `Location.full_name`。行政區清單的管理見 [核心基礎設施](../shared_application_and_persistence_foundation/core_infrastructure.md)。
2. 地址無法選出地點時，`_from_coordinates` 先檢查緯度 21.9 至 26.5、經度 118.0 至 122.0，包含邊界。通過後逐筆比較經緯度皆有值的地點。`_distance` 以地球半徑 6,371 公里計算大圓距離，最近地點距離小於或等於 15 公里才採用。

座標比對找的是最近的服務地點，無法判斷精確的行政區邊界。`OUTSIDE_TAIWAN` 也可能表示資料庫缺少附近地點的座標，不能據此斷定使用者身在境外。

### 預設地點

`query_preset` 只接受 `home` 與 `office`，分別讀取 `User.home_location_id` 與 `User.work_location_id`，再以 `session.get(Location, location_id)` 直接取出地點。其他參數值會在開啟工作階段前引發 `ValueError`。

找不到使用者、未設定編號或編號對應的地點不存在，都會回傳 `PRESET_NOT_SET`。設定與儲存流程見 [使用者管理與查詢紀錄](user_management_and_query_history.md)。

## 共用預報查詢

`app/weather/service.py` 的 `WeatherService.get_forecasts_by_locations(session, location_ids)` 接受呼叫端管理的 `Session`，回傳 `dict[int, list[Weather]]`。每個要求的地點編號都會有對應的清單。多地點的預報只執行一次 SQL 查詢，地點解析與使用者查詢另計。

```mermaid
flowchart LR
    A["地點編號清單"] --> B["篩選 fetched_at 大於或等於目前 UTC 時間減 6.5 小時的資料"]
    B --> C["依 location_id 分組取最大 fetched_at"]
    C --> D["以 location_id 和 fetched_at 連回 weather"]
    D --> E["只保留 end_time 晚於目前時間的時段"]
    E --> F["依 start_time 遞增排序"]
    F --> G["在應用程式內為每個地點保留前 8 筆"]
    A --> H["為每個地點建立空清單"]
    H --> G
```

### 批次與時段的邊界

資料庫以不帶時區的時間欄位儲存 UTC。服務只讀取一次目前的 UTC 時間，移除時區資訊後，同時用於批次與時段篩選，避免 PostgreSQL 依連線時區解讀欄位。

假設查詢時間為同日 UTC 12:00，批次門檻就是 05:30。

| 資料狀況 | 查詢結果 |
| --- | --- |
| 甲地最新批次為 05:30，乙地為 11:00 | 兩地各自採用最新批次，甲地恰好達到門檻 |
| 丙地最新批次為 05:29 | 丙地保留空清單 |
| 時段為 09:00 至 12:00、12:00 至 15:00 | 前一時段已結束，只保留後一時段 |
| 最新批次所有時段都已結束，較早批次仍有未結束時段 | 回傳空清單，因為先選定批次才篩選時段 |

服務只檢查 `end_time > utc_now`，因此也會保留已開始但尚未結束的時段。`MAX_FORECAST_PERIODS = 8` 限制每個地點的筆數。每筆通常涵蓋 3 小時，若首筆已開始或批次缺少時段，結果可能涵蓋不到未來完整的 24 小時。

## LINE 查詢的交易與回傳資料

三個工作流程預設使用 `SessionLocal`，也可透過 `session_factory` 注入工作階段工廠。每次呼叫都用 `session.begin()` 管理外層交易。下圖從已選定地點的 `_result_for_location` 開始。

```mermaid
sequenceDiagram
    participant L as LINE 事件處理
    participant W as 天氣查詢工作流程
    participant S as WeatherService
    participant D as 資料庫
    W->>S: 傳入同一個 Session 與單一地點編號
    S->>D: 查詢最新批次尚未結束的時段
    D-->>S: 回傳符合條件的資料列
    S-->>W: 回傳該地點的預報清單，可為空
    opt 已找到使用者
        W->>D: 建立儲存點並寫入 UserQuery
        alt 寫入成功
            D-->>W: 釋放儲存點
        else 寫入失敗
            D-->>W: 回復至儲存點
            W->>W: 記錄例外並繼續組裝結果
        end
    end
    W->>W: 將預報複製為 ForecastData 元組
    W->>D: 正常結束外層交易並提交
    W-->>L: 回傳 FORECAST 或 NO_WEATHER
```

- **紀錄時機**　只要選定地點且預報讀取正常完成，已知使用者就會留下查詢紀錄，即使結果為 `NO_WEATHER`。文字和分享位置允許匿名查詢。沒有使用者或尚未選定地點時，略過紀錄。
- **失敗處理**　`_record_history` 在 `session.begin_nested()` 內執行 `session.flush()`，寫入失敗會記錄 `Failed to record Query History` 與 `location_id`。預報讀取本身的資料庫例外會向上傳遞，呼叫端可據此區分讀取失敗與空清單。
- **回傳欄位**　`WeatherQueryResult.forecast` 由不可變的 `ForecastData` 組成，每筆包含 `start_time`、`end_time`、`fetched_at`、`weather_emoji`、`precipitation_probability` 和 `max_temperature`。LINE 呈現層可以在工作階段關閉後讀取這些值。

## 公開預報 API

`GET /weather/forecasts` 接受 `county` 或可重複的 `location`，兩者必須擇一。成功回應帶有 `Cache-Control: public, max-age=60`。這是 HTTP 快取期限，資料庫中的批次仍依 6.5 小時門檻篩選。

| 請求範例 | 比對與排序 | 查無地點時 |
| --- | --- | --- |
| `GET /weather/forecasts?county=臺北市` | 精確比對 `Location.county`，依 `Location.id` 遞增排列 | HTTP 404，`County not found` |
| `GET /weather/forecasts?location=臺北市中正區&location=新北市永和區` | 最多 20 個值，以 `Location.full_name.in_(location)` 比對，依名稱第一次出現的順序排列 | 略過未命中名稱，全部未命中仍回傳 HTTP 200 與 `{"locations":[]}` |

兩種參數都未提供或同時提供時，回傳 HTTP 422 與 `Provide either county or location`。超過 20 個 `location` 值也會觸發 HTTP 422。重複傳入同一名稱不會讓同一筆地點重複出現。此入口不做文字查詢的「台」轉「臺」或部分比對，請使用資料庫中的完整名稱。

### 回應結構

`app/weather/schemas.py` 定義三層回應。下例假設兩個地點都存在，第一個地點有一筆可用預報，第二個地點沒有可用預報。

```json
{
  "locations": [
    {
      "county": "臺北市",
      "district": "中正區",
      "full_name": "臺北市中正區",
      "forecast": [
        {
          "start_time": "2026-12-25T12:00:00Z",
          "end_time": "2026-12-25T15:00:00Z",
          "weather_condition": "多雲",
          "weather_emoji": "⛅",
          "precipitation_probability": 20,
          "min_temperature": 17,
          "max_temperature": 20
        }
      ]
    },
    {
      "county": "新北市",
      "district": "永和區",
      "full_name": "新北市永和區",
      "forecast": []
    }
  ]
}
```

`ForecastsResponse.locations` 包含各筆 `LocationForecast`。每個 `forecast` 元素由 `ForecastPeriod.model_validate(period)` 直接讀取 ORM 屬性。`UtcDatetime` 將原本就以 UTC 儲存的時間標記為 UTC，序列化後以 `Z` 結尾。天氣圖示、降雨機率和最高、最低溫都可為 `null`。公開回應不含 `fetched_at` 或 `raw_description`。

## 資料模型與排查順序

`app/weather/models.py` 將行政區、預報與更新任務映射到三張表。索引與權限的演進見 [資料庫結構與遷移](../shared_application_and_persistence_foundation/database_schema_and_migrations.md)。

| 模型 | 維護時應留意的約束 |
| --- | --- |
| `Location` | `geocode` 唯一，`full_name` 有索引。經緯度可為空，缺少任一座標就無法參與最近地點比對。 |
| `Weather` | `location_id` 參照 `location.id`，一個地點可有多筆預報。`(location_id, start_time, end_time, fetched_at)` 組合唯一，允許不同批次預報同一時段。降雨機率有值時須介於 0 至 100。 |
| `Task` | 依縣市記錄更新任務的起訖時間、成功狀態、錯誤、嘗試次數和處理筆數。預報查詢不依賴任務的成功旗標。 |

排查「沒有預報」時，先看回應是否包含地點。若地點缺席，先核對入口的地名比對規則。若地點存在但 `forecast` 為空，先查該地點最新的 `fetched_at`，再檢查同批次的 `end_time`。若整個縣市的批次都過舊，再對照 `Task` 的執行時間與錯誤訊息。
