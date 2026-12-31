# LIFF 住家與公司地點設定前端

使用者從 LINE 開啟設定頁，選擇住家或公司，再指定縣市與行政區。頁面每次只儲存一個地點，成功後可留在原頁設定另一個。日後使用快捷查詢時，機器人直接使用已儲存的地點識別碼，省去重新解析地名的步驟。

## 系統位置與元件分工

[LINE 事件處理](line_webhook_and_event_processing.md)中的 `app/line/postback.py` 會將 `settings.BASE_URL` 與 `/static/liff/location/index.html` 組成完整網址，再回覆給使用者。使用者開啟連結後，瀏覽器直接向 FastAPI 提交設定。這次操作使用 LINE 存取權杖，無須沿用原事件的回覆權杖。

```mermaid
flowchart TD
    A["LINE 地點設定操作"] -->|回覆連結| B["瀏覽器開啟 index.html"]
    S["FastAPI 掛載 /static"] -->|提供頁面、樣式與程式| B
    B -->|建立| C["LocationApp"]
    C <-->|登入與取得存取權杖| D["LINE LIFF SDK"]
    S -->|提供行政區清單| C
    C <-->|更新選項與接收操作| E["地點設定表單"]
    C -->|送出地點與存取權杖| F["POST /users/locations"]
    F -->|驗證身分並儲存| G["使用者的住家或公司地點識別碼"]
    G -->|供後續查詢讀取| H["預設地點天氣查詢"]
```

`app/main.py` 將 `static/` 掛載到 `/static`。`static/liff/location/index.html` 定義表單、訊息區與載入畫面，載入 `style.css`、LINE 提供的 LIFF SDK 與 `app.js`。所有前端狀態與事件處理都集中在 `static/liff/location/app.js` 的 `LocationApp`。頁面只讀取行政區清單，開啟時不會查詢或回填使用者先前儲存的地點。

## 啟動與登入

`DOMContentLoaded` 觸發後，`waitForLIFF()` 立即檢查全域變數 `liff`，之後每隔 100 毫秒再檢查一次，最多檢查 50 次。若逾時，頁面直接在 `#message` 提示重新整理，此時尚未建立 `LocationApp`，也沒有綁定表單事件。

```mermaid
sequenceDiagram
    participant B as 瀏覽器
    participant A as LocationApp
    participant L as LIFF SDK
    participant S as 靜態檔案服務
    B->>A: 偵測到 liff 後建立實例
    A->>B: setupEventListeners() 綁定表單事件
    A->>L: liff.init({ liffId })
    L-->>A: 初始化完成
    A->>L: ensureAuth() 檢查登入與權杖
    opt 未登入、權杖為空或讀取權杖失敗
        A->>L: liff.login({ redirectUri: window.location.href })
    end
    Note over B,A: 若原頁仍在執行，初始化會繼續
    A->>A: ensureData() 檢查記憶體中的清單
    opt 尚無行政區資料
        A->>S: GET /static/data/tw_admin_divisions.json
        S-->>A: 回傳縣市與行政區對照表
    end
    A->>B: populateCounties() 填入縣市
```

`init()` 使用固定的 LIFF ID `2007938807-GQzRrDoy`。`isInitialized` 只代表事件已綁定，無法用來判斷登入或資料是否就緒。`ensureAuth()` 呼叫登入後就返回，外層沒有等待登入完成的判斷。因此，即使選單已有資料，送出前仍須重新取得權杖。

## 行政區資料與表單連動

`loadAdminData()` 要求 HTTP 回應成功，且解析出的 JSON 是有鍵值的物件，每個值都必須是非空陣列。通過檢查後才會寫入實例的 `adminData`。例如，`adminData["連江縣"]` 包含 `南竿鄉`、`北竿鄉` 等選項。載入時沒有逐項檢查元素型別，排序時則會對元素呼叫 `localeCompare()`。

| 操作 | 畫面與狀態變化 |
| --- | --- |
| 首次填入縣市 | `populateCounties()` 排序縣市名稱，保留「請選擇縣市」空白選項。地點類型預設為住家，行政區與確認按鈕停用。 |
| 更換縣市 | `updateDistricts()` 先清除舊行政區，再排序並填入新縣市的行政區。縣市為空時停用行政區。 |
| 更換地點類型或行政區 | `validateForm()` 檢查類型、縣市、行政區是否都有值。切換住家與公司會保留目前的縣市及行政區。 |
| 按下「清除」 | `resetForm()` 選回住家、清空縣市與行政區、停用行政區及確認按鈕，並隱藏訊息。已載入的清單與後端設定都會保留。 |

### 清單空白時如何恢復

```mermaid
flowchart TD
    A["縣市欄位取得焦點"] --> B{"已有資料或正在復原？"}
    B -->|是| C["直接返回"]
    B -->|否| D["ensureDataLoaded() 嘗試載入"]
    E["縣市變更為含有重試字樣的空值選項"] --> F["forceRecover() 嘗試復原"]
    D --> G["檢查登入、取得清單並填入縣市"]
    F -->|未在復原中| G
    G -->|成功| H["重設失敗次數"]
    G -->|失敗| I{"累計失敗達兩次？"}
    I -->|否| J["顯示可選取的重試提示"]
    I -->|是| K["停用提示選項並建議重新開啟"]
```

兩條手動復原路徑共用 `isLoadingAdminData` 防止彼此重複執行，並在 `finally` 釋放旗標。`maxRetries = 2` 決定何時改變提示。即使重試選項已停用，只要資料仍空白，欄位再次取得焦點仍可觸發載入。`forceRecover()` 也會經過 `ensureData()`，已有資料時會沿用快取。

登入後的自動輪詢有不同的觸發條件。只有 `init()` 執行完 `populateCounties()`，才會排定 500 毫秒後檢查資料。若屆時仍為空，`tryResumeFlowWithPolling()` 會在預設 5 秒內反覆確認登入與權杖，未成功時等待 300 毫秒再試，逾時則提供重試選項。**首次下載或解析失敗會直接進入初始化錯誤處理，跳過輪詢排程。** 此時可讓縣市欄位重新取得焦點來觸發復原。

## 送出設定與回應處理

表單的 `submit` 事件會呼叫 `preventDefault()`。`submitForm()` 隱藏表單並顯示載入畫面，再檢查類型是否為 `home` 或 `work`、縣市是否存在，以及行政區是否屬於該縣市。任一項不符就顯示錯誤，不會送出請求。

通過檢查後，前端呼叫 `getAccessTokenSafely()`，向 `POST /users/locations` 傳送 `Content-Type: application/json` 與 `Authorization: Bearer ${accessToken}`。例如，將住家設在連江縣南竿鄉時，請求內容如下。

```json
{
  "location_type": "home",
  "county": "連江縣",
  "district": "南竿鄉"
}
```

後端透過 `get_current_line_user_id_from_access_token` 辨識使用者，請求內容不含使用者識別碼。身分驗證與行政區資料管理見[核心基礎設施](../shared_application_and_persistence_foundation/core_infrastructure.md)。後端驗證地點並依類型更新 `home_location_id` 或 `work_location_id`，詳見[使用者管理與查詢紀錄](../weather_and_user_domain_services/user_management_and_query_history.md)。

| 結果 | 前端行為 |
| --- | --- |
| 送出前取不到權杖 | 顯示登入過期提示，立即呼叫 `redirectToLogin()`，不送出請求。 |
| HTTP 401 | `handleError()` 顯示登入過期訊息，2 秒後重新登入。兩種重新登入流程都沒有自動重送設定的步驟。 |
| HTTP 400 或 500 | 分別提示重新填寫或稍後再試。前端不顯示後端的錯誤細節。 |
| 其他未成功的 HTTP 狀態 | 顯示「設定失敗，請重試」。 |
| HTTP 成功且可解析為 JSON | 依送出的類型顯示住家或公司設定成功，保留選項與視窗，方便繼續設定。 |
| 網路請求或 JSON 解析失敗 | 交由 `handleError()` 顯示例外訊息，沒有訊息時使用預設提示。 |

成功分支會執行 `response.json()`，但不讀取 `LocationSettingResponse` 的 `success`、`message`、`location_type` 或 `location`。若 API 改成回傳空白的 HTTP 204，即使後端已寫入，前端仍會因解析失敗而顯示錯誤。

`finally` 會呼叫 `showLoading(false)` 恢復表單。`showMessage()` 使用 `textContent` 顯示訊息，成功與錯誤訊息會在 5 秒後隱藏，一般提示則為 3 秒。

## 維護與排查

- **頁面仍使用舊版程式**時，核對 `index.html` 中 `style.css` 與 `app.js` 的 `?v=`。版本腳本 `scripts/update_liff_version.sh` 會同步更新這兩個查詢參數與 `app.js` 的 `AUTO_UPDATE_VERSION` 註解，行政區 JSON 的網址則維持不變。相關流程見[發版與發布自動化](../release_and_deployment/release_and_publishing_automation.md)。
- **設定連結無法開啟**時，先核對機器人回覆的網址及靜態頁是否可達，檢查方法見 [LINE 機器人維運](line_bot_operations.md)。若能開啟頁面但沒有選項，再分別檢查 SDK 載入、登入狀態與行政區 JSON 回應。
- **確認儲存結果**時，可依序設定兩個不同的地點，回到 LINE 分別查詢住家和公司，核對各自的預報地點。重新開啟表單只會看到預設值，無法藉此確認寫入結果。
