# 核心基礎設施

`app/core` 為 WeaMind 的 FastAPI 路由與 LINE 事件處理器提供共用設定、日誌、資料庫工作階段、LIFF 身分驗證、行政區比對與短時間防重複處理。各呼叫端自行決定何時提交交易、如何解析地點，以及哪些操作需要鎖定。

## 元件依賴與初始化時機

下圖的箭頭由使用端指向依賴項目。從請求入口往右讀，可看出哪些操作需要外部服務，哪些只查詢程序內的資料。

```mermaid
flowchart LR
    Main["應用程式入口 app.main"] --> Config["設定與日誌 config.py"]
    User["使用者地點路由"] --> Auth["身分驗證 auth.py"]
    Auth --> Config
    Auth --> Line["LINE 驗證與個人資料 API"]
    User --> Db["工作階段與模型基底 database.py"]
    Weather["天氣路由與查詢流程"] --> Db
    Db --> Config
    Db --> Sql["PostgreSQL 或 SQLite"]
    Weather --> Resolver["分享地點解析"]
    Resolver --> Admin["行政區比對 admin_divisions.py"]
    Admin --> Data["臺灣行政區靜態檔"]
    Event["LINE 回傳事件處理器"] --> Lock["處理鎖 processing_lock.py"]
    Lock --> Config
    Lock --> Redis["Redis 共用鍵"]
```

`app/core/__init__.py` 只有套件說明。各子模組在首次匯入時建立自己的物件，生命週期以 Python 程序為單位。

| 時機 | 建立或執行的項目 | 維護時要注意的行為 |
| --- | --- | --- |
| 匯入 `app.core.config` | `settings = Settings()` | 缺少必填值會中止匯入，影響應用程式與使用同一設定的 Alembic |
| 匯入 `app.core.database` | `engine`、`SessionLocal`、`Base` | 建立引擎與工廠，等呼叫端需要時才建立個別 `Session` |
| 匯入 `app.core.admin_divisions` | `admin_divisions_manager` | 立即讀取靜態檔，後續查詢都使用同一份集合 |
| 匯入 `app.core.processing_lock` | `processing_lock_service` | 初始沒有 Redis 用戶端，第一次需要鎖時才連線 |
| 載入 `app/main.py` | 匯入路由後呼叫 `setup_logging()`，再建立 FastAPI 應用程式 | 匯入期間的訊息可能早於應用程式的日誌設定 |

多個工作程序各自持有設定、連線池與行政區集合。更新環境變數或行政區檔案後，需重新載入相關程序。跨程序的防重複效果來自共用 Redis 中的鍵。

## 設定與日誌

`app/core/config.py` 的 `Settings` 繼承 `BaseSettings`，從環境變數與工作目錄下的 UTF-8 `.env` 讀取設定，忽略未宣告欄位。環境變數優先於 `.env`。檔案路徑用的 `BASE_DIR` 則由 `config.py` 的實際位置推得，指向專案根目錄。

| 設定 | 預設值或必要條件 | 用途 |
| --- | --- | --- |
| `APP_NAME`、`ENV`、`DEBUG` | `WeaMind API`、`development`、`False` | 應用程式名稱、環境判斷與除錯輸出 |
| `POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_HOST`、`POSTGRES_DB` | 全部必填 | 組成 PostgreSQL 連線字串。即使指定 `DATABASE_URL`，仍須通過這些欄位的驗證 |
| `POSTGRES_PORT`、`DATABASE_URL` | `5432`、`None` | `settings.database_url` 優先採用非空的 `DATABASE_URL`，否則以 `postgresql+psycopg` 與上述欄位組合 |
| `LINE_CHANNEL_SECRET`、`LINE_CHANNEL_ACCESS_TOKEN` | 必填 | 分別供 Webhook 簽章驗證與機器人回覆使用 |
| `LINE_CHANNEL_ID` | `None` | 核對簽發 LIFF 使用者權杖的 LINE Login 頻道，驗證時必須有值 |
| `BASE_URL` | 必填 | `app/line/postback.py` 用它組合 `/static/liff/location/index.html` 連結 |
| `PROCESSING_LOCK_ENABLED`、`PROCESSING_LOCK_TTL_SECONDS` | `True`、`1` | 控制是否防止重複操作，以及鍵的存活秒數 |
| `REDIS_URL` | `redis://redis:6379/0` | 指向共用的 Redis 資料庫，空值會略過鎖定 |

`ENV` 比對時忽略大小寫。`development` 與 `dev` 會啟用 FastAPI 的互動文件，其他環境在 `app/main.py` 關閉文件與 OpenAPI 端點。只有 `production` 與 `prod` 會觸發正式環境的日誌限制。

### 如何判讀日誌

`setup_logging()` 將含毫秒、模組名稱與行號的訊息送至標準輸出與 `logs/app.log`。檔案採 UTF-8，輪替門檻為 1,000,000 位元組，最多保留 3 份備份。`uvicorn` 與 `uvicorn.access` 使用 `INFO`，並掛上同一個檔案處理器。

- 根記錄器預設為 `INFO`，僅在非正式環境且 `DEBUG=True` 時設為 `DEBUG`。
- `sqlalchemy.engine` 依 `DEBUG` 切換為 `INFO` 或 `WARNING`，引擎的 `echo` 也直接跟隨 `DEBUG`。正式環境的根記錄層級無法取代這兩項設定。
- `httpx` 與 `httpcore` 在所有環境皆設為 `WARNING`。LINE 驗證請求的查詢字串含有權杖，排查問題時應避免記錄完整網址、請求標頭或原始例外。

## 資料庫工作階段與交易

`app/core/database.py` 以 `settings.database_url` 建立同步 SQLAlchemy 引擎。所有連線池都啟用 `pool_pre_ping=True`，取出連線時先檢查可用性。網址以 `sqlite` 開頭時，另設 `StaticPool` 與 `check_same_thread=False`，讓同一引擎重用單一連線。

`SessionLocal` 綁定引擎並設定 `autoflush=False`、`autocommit=False`、`future=True`。若查詢必須讀到尚未寫入資料庫的變更，呼叫端需在適當時機呼叫 `flush()`。**取得工作階段不代表離開時會自動提交。**

| 呼叫端 | 取得方式 | 交易與清理責任 |
| --- | --- | --- |
| `app/user/router.py`、`app/weather/router.py` | `Depends(get_session)` | 依賴函式建立並交出工作階段，在 `finally` 中呼叫 `close()`。例如 `app/user/service.py` 更新地點後自行呼叫 `commit()` 與 `refresh(user)` |
| `app/weather/workflow.py` | 預設使用 `SessionLocal`，可注入 `session_factory` | `with factory() as session, session.begin()` 包住一次查詢，正常退出時提交，例外傳出時回滾，最後關閉工作階段 |
| `app/line/service.py`、`app/line/postback.py` | `with SessionLocal() as session` | 區塊結束時關閉工作階段，寫入操作由相關服務管理提交 |

`Base` 繼承 `DeclarativeBase`。`migrations/env.py` 匯入 `User`、`UserQuery`、`Location`、`Task` 與 `Weather`，讓 Alembic 能透過 `Base.metadata` 取得模型定義，並使用同一個 `settings.database_url`。新增模型時要確認遷移環境也會匯入它。資料表與權限演進見[資料庫結構與遷移](database_schema_and_migrations.md)。

## LIFF 如何取得可信的使用者身分

`POST /users/locations` 透過 `HTTPBearer` 取出使用者的存取權杖。`get_current_line_user_id_from_access_token()` 把 `token.credentials` 交給 `verify_line_access_token()`，成功後將 LINE 回傳的 `userId` 注入路由。請求本文只提供地點設定，使用者身分由後端驗證取得。

```mermaid
sequenceDiagram
    participant L as LIFF 地點設定頁
    participant R as 使用者地點路由
    participant A as 身分驗證依賴
    participant V as LINE 權杖驗證端點
    participant P as LINE 個人資料端點
    participant S as 使用者服務
    L->>R: POST /users/locations，附上 Bearer 權杖
    R->>A: 取出權杖並檢查 LINE_CHANNEL_ID
    alt 頻道設定缺漏或只有空白
        A-->>R: 回報設定錯誤 500
    else 已設定頻道
        A->>V: GET /oauth2/v2.1/verify，傳入 access_token
        V-->>A: 回傳驗證結果
        alt 狀態為 200、頻道相符且仍有效
            A->>P: GET /v2/profile，使用 Authorization 標頭
            P-->>A: 回傳個人資料
            alt 狀態為 200 且有 userId
                A-->>R: 提供 line_user_id
                R->>S: 傳入身分、地點設定與工作階段
            else 個人資料無法使用
                A-->>R: 拒絕驗證 401
            end
        else 權杖未通過檢查
            A-->>R: 拒絕驗證 401
        end
    end
```

兩次請求都送往 `https://api.line.me`，各自使用 `httpx.AsyncClient` 並設定 `timeout=10.0`。第一步要求 `client_id` 等於去除頭尾空白的 `LINE_CHANNEL_ID`，且 `expires_in > 0`。缺少 `expires_in` 時按零處理。

| 驗證函式回傳的錯誤 | 觸發條件 | 排查重點 |
| --- | --- | --- |
| `500` | 預期頻道為空，尚未呼叫 LINE | 檢查簽發權杖的 LINE Login 頻道設定，所有環境都會拒絕缺少頻道的請求 |
| `503` | 任一步驟拋出 `httpx.RequestError`，包括網路逾時 | 檢查對外連線與網路狀態 |
| `401` | 任一端點回傳非 `200`、頻道不符、權杖過期、缺少 `userId` 或回應解析失敗 | 先確認失敗步驟。即使 LINE 回傳 HTTP 5xx，本函式也會轉成 `401` |

`_AccessTokenRejectedError` 只攜帶固定且不含憑證的拒絕原因。例外處理器省略原始例外鏈，避免把含權杖的資料帶入日誌或回應。缺少 Bearer 憑證時，請求先由 `HTTPBearer` 處理。前端與寫入流程分見 [LIFF 地點設定前端](../user_interaction_and_line_integration/liff_location_settings_frontend.md)與[使用者管理與查詢紀錄](../weather_and_user_domain_services/user_management_and_query_history.md)。

## 分享地址如何對應到資料庫地點

`AdminDivisionsManager` 從專案根目錄的 `static/data/tw_admin_divisions.json` 讀取縣市及所屬鄉鎮市區，逐一串接成完整名稱，放入去重的 `set[str]`。例如「臺北市」與「信義區」組成「臺北市信義區」。`is_valid_taiwan_division()` 委派給 `is_valid_division()` 做精確比對。

```mermaid
flowchart TD
    Input["分享地點包含座標，可能附帶地址"] --> Addr{"有可擷取的行政區名稱嗎？"}
    Addr -->|有| Normalize["地址解析器將台轉為臺"]
    Normalize --> Valid{"完整名稱在行政區集合內嗎？"}
    Valid -->|是| Query["依 Location.full_name 查詢資料庫"]
    Query --> Found{"找到地點嗎？"}
    Found -->|是| Result["使用已儲存的地點"]
    Addr -->|否| Coord["檢查座標範圍並嘗試尋找最近地點"]
    Valid -->|否| Coord
    Found -->|否| Coord
    Coord -->|找到| Result
    Coord -->|找不到| Outside["回傳 QueryOutcome.OUTSIDE_TAIWAN"]
```

地址擷取、字形正規化與座標備援由 `app/weather/location_resolution.py` 負責。靜態清單只確認名稱組合，無法保證資料庫有對應的 `Location`。LIFF 儲存地點時則由 `app/user/service.py` 直接呼叫 `get_location_by_county_district()`。

檔案不存在或載入發生例外時，管理器會記錄錯誤並改用空集合，所有名稱比對都會失敗。若分享地址總是改走座標查詢，可先檢查 `admin_divisions_manager.get_valid_divisions_count()`。若為零，先確認檔案路徑、可讀性與 JSON 結構。完整查詢流程見[天氣預報與地點解析](../weather_and_user_domain_services/weather_forecasting_and_location_resolution.md)。

## LINE 回傳事件的短時間防重複處理

`app/line/postback.py` 的 `prepare_postback()` 決定 `PostbackPlan.requires_lock`。預設地點天氣查詢與最近查詢紀錄需要鎖；要求分享目前位置、開啟地點設定與無效操作都略過鎖。一般文字與位置訊息也不經過這段判斷。

```mermaid
flowchart TD
    Start["收到 LINE 回傳事件"] --> Check{"有 reply_token 與 user_id 嗎？"}
    Check -->|否| Stop["回傳 EventOutcome.HANDLER_ERROR"]
    Check -->|是| Plan["呼叫 prepare_postback()"]
    Plan --> Need{"操作需要鎖且功能已啟用嗎？"}
    Need -->|否| Run["執行 execute_postback() 並回覆"]
    Need -->|是| Key["依使用者建立鎖鍵"]
    Key --> Ready{"有鍵且 Redis 用戶端可用嗎？"}
    Ready -->|否| Run
    Ready -->|是| Set["以 SET NX EX 嘗試寫入"]
    Set -->|寫入成功| Run
    Set -->|連線或 Redis 操作錯誤| Reset["清除用戶端，下一次重新連線"]
    Reset --> Run
    Set -->|鍵已存在| Deny["回覆 plan.lock_denied_recipe，略過執行"]
```

`build_lock_key()` 從事件來源取得 `user_id`，組成 `processing:user:{user_id}`。單獨呼叫時，缺少識別碼會得到 `None`。實際的 `handle_postback_event()` 會在建立計畫前先拒絕缺少識別碼的事件。

**`try_acquire_lock()` 回傳 `True` 表示允許繼續，無法據此判斷 Redis 是否寫入成功。** 只有 Redis 確認鍵已存在而未寫入時才回傳 `False`。

- 首次連線時，`_get_redis_client()` 以 `redis.from_url()` 建立用戶端並執行 `ping()`。連線和通訊的逾時各設為 0.5 秒，後續請求重用用戶端。
- `redis_client.set(key, "1", ex=ttl_seconds, nx=True)` 在同一個操作中檢查鍵是否存在、寫入並設定到期時間。完成處理後不主動解鎖，也不延長期限。
- 功能停用、`REDIS_URL` 為空，或連線與寫入遇到 `ConnectionError`、`RedisError` 時，請求仍可繼續。Redis 故障期間可能重複執行，排查時應查看連線與取得鎖的警告。

鍵只包含使用者識別碼。以預設 1 秒為例，使用者查完住家天氣後立刻點選最近查詢紀錄，即使第一個操作已完成，第二個仍可能被擋下。反過來，第一個操作若超過 1 秒，鍵到期後另一個操作就能開始。這個機制無法保證每個事件只執行一次。事件分派與回覆細節見 [LINE Webhook 與事件處理](../user_interaction_and_line_integration/line_webhook_and_event_processing.md)。

## 容器環境的檢查重點

| 來源檔案 | 與核心模組的關係 |
| --- | --- |
| `Dockerfile` | 工作目錄為 `/code`，複製專案後，行政區檔案應位於 `/code/static/data/tw_admin_divisions.json`，日誌目錄為 `/code/logs` |
| `docker-compose.yml` | 應用程式從 `.env` 注入變數，與 `db`、`redis` 共用網路。容器間連線使用資料庫內部連接埠 `5432`，主機映射為 `5433` |
| `docker-compose.dev.yml` | 設定 `ENV=development`，將專案掛載至 `/code`，並將 `./logs` 掛載至 `/code/logs`。排查靜態資料時需檢查主機上的檔案 |
| `docker-compose.prod.yml` | 正式應用程式在 k3s 執行。Compose 的 `app` 預設停用，啟用後設定 `ENV=production` 並掛載日誌目錄。Redis 啟用 ACL，應確認 `REDIS_URL` 具備對應的驗證資訊 |

更多環境差異見[容器化與執行環境部署](../release_and_deployment/containerization_and_runtime_deployment.md)。
