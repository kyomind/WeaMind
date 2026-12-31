# 使用者互動與 LINE 整合

本模組負責 WeaMind 與 LINE 平台之間的互動，涵蓋 Webhook 事件處理、天氣預報呈現、個人地點設定與圖文選單維運。

使用者可以透過文字輸入、分享位置或圖文選單查詢天氣，也能透過 LIFF 設定住家與公司地點，方便日後快速查詢。

## 模組架構

```mermaid
flowchart TD
    U["LINE 使用者"] -->|輸入地名或分享位置| L["LINE 平台"]
    U -->|點選按鈕| M["圖文選單"]
    M -->|回傳選單操作| L
    M -->|開啟地點設定| F["LIFF 地點設定前端"]

    L -->|POST /line/webhook| W["Webhook 驗證與事件分派"]
    W --> H["事件處理函式"]
    H -->|查詢預報| T["天氣預報與地點解析"]
    H -->|管理使用者與讀取紀錄| S["使用者管理與查詢紀錄"]
    T -->|查詢結果| P["天氣呈現"]
    P -->|回覆描述| R["LINE 訊息傳送"]
    H -->|操作提示與選項| R
    R -->|LINE Messaging API| L
    L -->|顯示回覆| U

    F -->|POST /users/locations| S
    O["圖文選單管理腳本"] -->|建立與管理選單| M
    C["健康檢查腳本"] -->|檢查頁面與 SDK| F
```

模組將事件處理、回覆內容與訊息傳送分開，並將地點解析、預報查詢及使用者資料管理交由對應的領域服務負責。

## 主要互動流程

- **天氣查詢**：Webhook 驗證請求簽章後，由背景工作依序分派事件。事件處理函式取得查詢結果後，建立預報、候選地點或操作提示，再透過 LINE Messaging API 回覆。
- **快捷查詢**：使用者透過圖文選單查詢住家、公司或最近查過的地點。點選最近查詢的地點後，會以地點全名發起新的文字查詢。
- **地點設定**：使用者開啟 LIFF 頁面，選擇地點類型、縣市與行政區。前端使用 LINE 存取權杖向後端提交設定，供後續快捷查詢使用。

Webhook 的 HTTP 200 僅代表請求已受理。事件處理與訊息傳送是否成功，須另外確認 `EventOutcome`、`SendResult` 與相關日誌。

## 核心元件

| 元件 | 主要程式位置 | 職責 |
| --- | --- | --- |
| [LINE Webhook 與事件處理](user_interaction_and_line_integration/line_webhook_and_event_processing.md) | `app/line/` | 驗證簽章、分派事件、處理選單操作、限制操作頻率與記錄指標。 |
| [LINE 訊息傳送與天氣呈現](user_interaction_and_line_integration/line_messaging_and_presentation.md) | `app/line/` | 格式化天氣預報、建立快捷回覆按鈕、傳送訊息與分類傳送錯誤。 |
| [LIFF 住家與公司地點設定前端](user_interaction_and_line_integration/liff_location_settings_frontend.md) | `static/liff/location/app.js` | 處理 LINE 登入、行政區選擇、表單驗證與地點設定提交。 |
| [LINE Bot 圖文選單管理與地點設定健康檢查](user_interaction_and_line_integration/line_bot_operations.md) | `scripts/` | 管理圖文選單、上傳圖片、切換預設選單與檢查 LIFF 頁面。 |
