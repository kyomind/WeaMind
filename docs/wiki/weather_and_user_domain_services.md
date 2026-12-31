# 天氣與使用者領域服務

`weather_and_user_domain_services` 負責地點解析、天氣預報查詢、使用者管理與查詢紀錄，為 LINE 機器人、LIFF 地點設定頁面及天氣地圖提供服務。

模組由 `app/weather` 與 `app/user` 組成，兩者共用行政區資料 `Location`，將天氣預報、使用者預設地點與查詢紀錄串聯起來。

## 系統架構

```mermaid
flowchart TD
    A["LINE 機器人"] -->|查詢天氣| D
    A -->|帳號管理與最近查詢| E
    B["LIFF 地點設定頁面"] -->|設定住家與公司| E
    C["天氣地圖"] -->|公開預報 API| F

    subgraph Domain["天氣與使用者領域服務"]
        D["天氣查詢工作流程"]
        G["地點解析"]
        F["預報查詢 WeatherService"]
        E["使用者服務"]
        D --> G
        D --> F
    end

    subgraph DB["PostgreSQL 資料庫"]
        H["行政區 Location"]
        I["天氣預報 Weather"]
        J["使用者 User"]
        K["查詢紀錄 UserQuery"]
    end

    G -->|比對地點| H
    F -->|讀取預報| I
    D -->|讀取帳號與預設地點| J
    D -->|新增紀錄| K
    E -->|管理帳號與預設地點| J
    E -->|查找行政區| H
    E -->|彙整最近查詢| K
    L["外部資料更新服務 weamind-data"] -->|定期寫入| I
```

`weamind-data` 獨立負責氣象資料的擷取與更新。WeaMind 查詢時直接讀取 PostgreSQL 中的預報資料，缺少可用預報時不會即時向外部氣象來源補抓。

## 核心元件

| 元件 | 程式碼位置 | 主要職責 |
| --- | --- | --- |
| [天氣預報與地點解析](weather_and_user_domain_services/weather_forecasting_and_location_resolution.md) | `app/weather` | 解析文字、分享位置與預設地點，查詢最新可用預報，提供公開預報 API，並記錄 LINE 天氣查詢。 |
| [使用者管理與查詢歷史](weather_and_user_domain_services/user_management_and_query_history.md) | `app/user` | 管理 LINE 帳號狀態、儲存住家與公司設定，整理最近查詢的地點。 |

## 天氣查詢與使用者資料的關係

LINE 天氣查詢會依輸入方式選出地點，再透過 `WeatherService` 取得預報。若已找到使用者帳號，查詢工作流程也會嘗試寫入查詢紀錄。

```mermaid
flowchart TD
    A["LINE 天氣查詢"] --> B{"查詢方式"}
    B -->|文字或分享位置| C["解析地點"]
    B -->|住家或公司| D["讀取使用者預設地點"]
    C --> E{"已確定單一地點？"}
    D --> E
    E -->|否| F["回傳地點解析或設定結果"]
    E -->|是| G["讀取最新可用預報"]
    G --> H{"找到使用者帳號？"}
    H -->|是| I["嘗試寫入查詢紀錄"]
    H -->|否| J["回傳預報或無預報結果"]
    I --> J
```

兩個子模組協作時遵循以下規則。

- **預報選取**：LINE 與天氣地圖共用相同規則，各地點分別選取最近 6.5 小時內的最新批次，最多回傳 8 個尚未結束的預報時段。
- **查詢紀錄**：已知使用者確定查詢地點並正常完成預報讀取後，即使沒有可用預報，也會嘗試留下紀錄。紀錄寫入失敗時仍可回傳天氣結果。
- **最近查詢**：使用者服務排除目前的住家與公司，依各地點最後查詢時間排序，最多提供 5 個不同地點。
- **公開查詢**：`GET /weather/forecasts` 支援縣市與多個行政區查詢，不讀取使用者資料，也不寫入查詢紀錄。
