# 使用者管理與查詢歷史

`app/user` 將 LINE 帳號對應到內部使用者，保存住家與公司設定，並提供最近查過的地點。天氣查詢流程負責寫入每次查詢，使用者服務則在讀取時排除目前的預設地點，整理出最多五個不同地點供 LINE 使用者再次查詢。

## 模組架構與資料流

`app/main.py` 掛載 `/static` 並註冊使用者、LINE 與天氣路由。LIFF 頁面透過同源 HTTP 請求設定地點。LINE 事件處理器直接呼叫服務函式，取得最近地點時不經過 HTTP API。

```mermaid
flowchart LR
    A["LIFF 地點設定頁面"] -->|提交設定| B["使用者路由 app/user/router.py"]
    B -->|驗證存取權杖| C["身分驗證 app/core/auth.py"]
    B -->|傳入已驗證的 LINE 使用者識別碼| D["使用者服務 app/user/service.py"]
    E["LINE 追蹤與取消追蹤事件"] -->|建立、重新啟用或停用| D
    F["LINE 最近查詢選單"] -->|讀取最近地點| D
    D -->|讀寫帳號與預設地點| G["使用者 User"]
    D -->|彙整紀錄| H["查詢歷史 UserQuery"]
    D -->|查找行政區| I["地點 Location"]
    J["天氣查詢 app/weather/workflow.py"] -->|讀取帳號與預設地點| G
    J -->|取得查詢地點| I
    J -->|新增紀錄| H
```

`app/user/models.py` 與 `app/weather/models.py` 共用 SQLAlchemy 的 `Base`。兩個模組透過同一份 `Location` 資料連接設定與歷史。整體分工見[天氣與使用者領域服務](../weather_and_user_domain_services.md)，工作階段與驗證依賴見[核心基礎設施](../shared_application_and_persistence_foundation/core_infrastructure.md)。

## 使用者與地點如何關聯

| 資料表與模型 | 欄位 | 用途與限制 |
| --- | --- | --- |
| `user`（`User`） | `id`、`line_user_id` | `id` 是自動遞增主鍵。外部識別碼 `line_user_id` 有唯一限制與索引。 |
| `user` | `home_location_id`、`work_location_id` | 各自參照 `location.id`，可分別留空。服務允許兩者指向同一地點。 |
| `user` | `is_active`、`created_at`、`updated_at` | 預設啟用。模型以 UTC 產生時間，更新資料時透過 `onupdate` 更新 `updated_at`。 |
| `user_query`（`UserQuery`） | `id`、`user_id`、`location_id` | 每筆查詢有獨立主鍵。兩個必填外鍵分別參照 `user.id` 與 `location.id`，同一人可重複查詢同一地點。 |
| `user_query` | `query_time` | 模型預設填入當下的 UTC 時間。`user_id` 與 `query_time` 各有索引。 |

`User.home_location` 和 `User.work_location` 分別指定對應的外鍵。這兩個關聯與 `UserQuery.user`、`UserQuery.location` 都採用 `lazy="select"`，存取尚未載入的關聯時可能再查詢資料庫。資料表演進見[資料庫結構與遷移](../shared_application_and_persistence_foundation/database_schema_and_migrations.md)。

## 帳號建立、停用與重新啟用

`get_user_by_line_id` 只比對 `line_user_id`，也會找到已停用的帳號。各入口對查詢結果的處理不同。

| 入口 | 找不到帳號 | 帳號已停用 |
| --- | --- | --- |
| LINE 追蹤事件 | `create_user_if_not_exists` 建立已啟用的帳號 | 將 `is_active` 改回 `True`，沿用原本的 `id` |
| LINE 取消追蹤事件 | `deactivate_user` 回傳 `None` | 維持停用，保留設定與歷史 |
| LIFF 設定合法地點類型、LINE 開啟最近查詢 | 先建立帳號，再處理設定或讀取清單 | 直接使用既有帳號，不會重新啟用 |
| 天氣查詢 | 不建立帳號，不記錄歷史。預設地點查詢回傳 `PRESET_NOT_SET` | 仍可查到帳號，寫入歷史時也不檢查 `is_active` |

建立或重新啟用帳號時，`create_user_if_not_exists` 會執行 `session.commit()` 和 `session.refresh()`。若帳號已啟用，函式直接回傳原物件。取消追蹤只將 `is_active` 設為 `False` 並提交，因此重新追蹤後仍可沿用先前的住家、公司與查詢紀錄。事件來源見 [LINE Webhook 與事件處理](../user_interaction_and_line_integration/line_webhook_and_event_processing.md)。

## 透過 LIFF 設定住家或公司

`app/user/router.py` 的路由前綴為 `/users`，因此完整端點是 `POST /users/locations`。請求使用 `Authorization: Bearer <LINE Access Token>`。`get_current_line_user_id_from_access_token` 驗證權杖所屬頻道與有效期限，再從 LINE 個人資料取得 `line_user_id`。用戶端不需要提供帳號識別碼。

`app/user/schemas.py` 的 `LocationSettingRequest` 要求三個字串欄位。以下範例將公司設為新北市永和區。

```json
{
  "location_type": "work",
  "county": "新北市",
  "district": "永和區"
}
```

成功時，路由以 `LocationSettingResponse` 回傳 HTTP 200。回應的 `location_type` 使用中文顯示名稱，`location` 直接串接請求中的縣市與行政區。

```json
{
  "success": true,
  "message": "公司地點設定成功",
  "location_type": "公司",
  "location": "新北市永和區"
}
```

| 設定請求的 `location_type` | 更新欄位 | 回應的 `location_type` | `query_preset` 接受的值 |
| --- | --- | --- | --- |
| `home` | `home_location_id` | 住家 | `home` |
| `work` | `work_location_id` | 公司 | `office` |

```mermaid
sequenceDiagram
    participant L as LIFF 設定頁面
    participant R as 使用者路由
    participant S as 使用者服務
    participant D as 資料庫
    L->>R: POST /users/locations
    R->>S: 驗證身分與請求結構後傳入設定
    alt 地點類型無效
        S-->>R: 無效的地點類型
        R-->>L: HTTP 400
    else 地點類型為 home 或 work
        S->>D: 依 LINE 使用者識別碼查找帳號
        opt 帳號不存在
            S->>D: 建立帳號並提交
        end
        S->>D: 精確比對縣市與行政區
        alt 找不到地點
            S-->>R: 地點不存在
            R-->>L: HTTP 400
        else 找到地點
            S->>D: 更新指定外鍵、提交並重新載入帳號
            S-->>R: 回傳成功狀態、訊息與地點
            R-->>L: HTTP 200 與中文設定結果
        end
    end
```

**帳號建立與設定更新分兩次提交。** 對首次使用者而言，若類型有效但地點不存在，回應雖為 HTTP 400，已建立的帳號仍會保留。若類型無效，服務在查找帳號前就會返回。設定成功只更新指定欄位，不會新增查詢歷史。

| HTTP 狀態碼 | 判讀方式 |
| --- | --- |
| `400` | 服務拒絕 `home`、`work` 以外的字串，或 `get_location_by_county_district` 找不到完全相符的資料列。原因放在 `detail`。 |
| `401` | 權杖驗證遭拒、過期或與設定的 LINE Login 頻道不符。 |
| `422` | 請求缺少必填欄位或欄位值無法通過結構驗證。 |
| `500`、`503` | 驗證依賴未設定 `LINE_CHANNEL_ID` 時回傳 `500`，向 LINE 發送請求發生網路錯誤時回傳 `503`。 |

前端如何取得權杖及送出表單，見 [LIFF 地點設定前端](../user_interaction_and_line_integration/liff_location_settings_frontend.md)。

## 天氣查詢何時寫入歷史

`app/weather/workflow.py` 的 `query_text`、`query_shared_location` 與 `query_preset` 在確定單一地點後，都會呼叫 `_result_for_location`。此函式先讀取預報，再呼叫 `_record_history`。因此，歷史代表使用者查過某個地點，無法據此判斷有沒有預報或 LINE 是否已送達回覆。

```mermaid
flowchart TD
    A["文字、分享位置或預設地點查詢"] --> B{"已確定單一地點？"}
    B -->|否| C["回傳解析結果或預設地點未設定，不寫入歷史"]
    B -->|是| D["讀取該地點的預報"]
    D --> E{"找到使用者帳號？"}
    E -->|否| F["略過歷史寫入"]
    E -->|是| G["建立交易儲存點，新增 UserQuery 並執行 flush"]
    G -->|成功| H["隨外層交易提交"]
    G -->|寫入失敗| I["回滾至儲存點並記錄例外"]
    F --> J["依預報內容回傳 FORECAST 或 NO_WEATHER"]
    H --> J
    I --> J
```

無效輸入、查無地點或仍有多個候選地點時，都不會新增紀錄。已知使用者查詢住家或公司時，只要找到對應地點，即使結果是 `NO_WEATHER` 也會嘗試記錄。`session.begin_nested()` 將歷史寫入隔離在儲存點內，讓 `flush()` 失敗時仍能回傳天氣結果。解析與預報選取規則見[天氣預報與地點解析](weather_forecasting_and_location_resolution.md)。

## 最近五個地點如何產生

`app/line/postback.py` 的 `_execute_recent_queries` 先將 LINE 使用者識別碼換成內部的 `User.id`，再呼叫 `get_recent_queries(session, user.id, limit=5)`。服務回傳依時間排列的 `list[Location]`。

1. 依內部主鍵讀取使用者。找不到帳號時回傳空清單，否則收集已設定的住家與公司地點編號。
2. 從 `user_query` 篩選該使用者的紀錄，排除目前的住家與公司，再依 `location_id` 分組。
3. 依每組的 `MAX(query_time)` 由新到舊排序，最後才套用 `limit`。時間相同時沒有第二排序條件。
4. 以 `Location.id.in_(location_ids)` 批次取得地點。由於這次查詢未指定順序，服務用編號建立字典，再按步驟 3 的順序取回物件，略過找不到的編號。
5. LINE 處理器在關閉工作階段前取出 `Location.full_name`。有結果時以地名作為 `MessageChoice` 的標籤與送出文字，沒有結果時以 `TextRecipe` 提示輸入地名。回覆格式見 [LINE 訊息與呈現](../user_interaction_and_line_integration/line_messaging_and_presentation.md)。

例如，從新到舊依序查過永和區、板橋區、永和區、中和區，且板橋區是目前的住家，清單會顯示永和區、中和區。即使最近連查永和區數十次，中和區仍有機會出現在清單中。若之後把住家改到其他地方，板橋區可依原查詢時間重新出現。

## 維護與排查

| 現象 | 優先檢查 |
| --- | --- |
| 公司設定成功，查詢卻失敗 | 確認設定端送出 `work`，查詢端傳入 `office`，並確認 `work_location_id` 指向現存地點。 |
| 查得到天氣，最近清單卻是空的 | 確認查詢當下已有帳號、地點未被目前設定排除，再搜尋 `Failed to record Query History`。首次開啟清單建立帳號後，不會補登過去的查詢。 |
| `GET /health` 正常，設定仍失敗 | `app/main.py` 的 `health` 固定回傳 `{"status": "ok"}`，未檢查資料庫或 LINE 驗證服務。依設定端點的狀態碼與 `detail` 排查。 |

修改設定或清單排序時，可先查看 `tests/user/test_user.py` 的 API、排除條件與大量重複查詢案例。`tests/weather/test_workflow.py` 涵蓋歷史寫入失敗後的交易狀態，`tests/line/test_postback.py` 則驗證選項組裝與工作階段關閉時機。
