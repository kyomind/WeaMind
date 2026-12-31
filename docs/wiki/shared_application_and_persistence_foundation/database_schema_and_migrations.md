# 資料庫結構與遷移

WeaMind 用 Alembic 管理 `line-bot` 與獨立氣象資料匯入服務 `weamind-data` 共用的 PostgreSQL。這個儲存庫負責定義資料表、索引、約束與角色授權。以下以 `migrations/versions/` 的最新版本 `bcec2f9b0ea0` 為準，個別環境的已套用版本須另行查詢。

## 系統分工與資料流

```mermaid
flowchart LR
    Source["外部氣象資料"] --> ETL["排程匯入服務 weamind-data"]
    ETL -->|維護地點與寫入預報| Forecast["地點與預報表 location、weather"]
    ETL -->|記錄各縣市執行結果| Task["任務表 task"]
    Forecast -->|查找地點與讀取預報| Bot["查詢服務 line-bot"]
    Bot -->|儲存偏好與查詢紀錄| Personal["使用者資料表 user、user_query"]
    Personal -->|提供預設與最近查詢地點| Bot
    Migration["Alembic 遷移腳本"] -.->|管理結構與授權| Forecast
    Migration -.->|管理結構與授權| Task
    Migration -.->|管理結構| Personal
```

兩個服務透過資料庫交換資料。變更預報欄位時，需一併檢查匯入端寫入的內容與查詢端選取批次的條件。服務邊界見 `docs/Architecture.md`，應用程式的連線與工作階段管理見[核心基礎設施](core_infrastructure.md)。

## 資料表與關聯

五張表都以自動遞增的整數 `id` 為主鍵。下圖的實線箭頭由外鍵欄位指向被參照的主鍵。每個使用者可分別設定住家與工作地點，兩者都能留空，也能指向同一地點。

```mermaid
flowchart LR
    U["使用者 user"] -->|可空的 home_location_id| L["地點 location.id"]
    U -->|可空的 work_location_id| L
    Q["查詢紀錄 user_query"] -->|必填的 user_id 指向 user.id| U
    Q -->|必填的 location_id| L
    W["預報 weather"] -->|必填的 location_id| L
    T["匯入任務 task，按縣市記錄，無外鍵"]
```

| 資料表 | 欄位與資料完整性 | 查詢與寫入注意事項 |
| --- | --- | --- |
| `user` | `line_user_id` 必填且唯一。`is_active` 預設為 `true`，`created_at`、`updated_at` 預設為 `now()`。 | 唯一索引 `ix_user_line_user_id` 防止重複建帳。遷移只設定時間欄位的新增預設值，未建立更新觸發器。 |
| `location` | `geocode` 唯一。`county`、`district`、`full_name`、`created_at`、`updated_at` 必填。`latitude`、`longitude` 為可空的 `NUMERIC(9,6)`。 | `ix_location_full_name` 是非唯一索引。直接以 SQL 新增地點時需提供兩個時間欄位。 |
| `weather` | 必填欄位包括地點、`start_time`、`end_time`、`fetched_at`、`weather_condition`、`raw_description`。`weather_emoji`、`min_temperature`、`max_temperature`、`precipitation_probability` 可空。 | `check_precipitation_probability` 將非空的降雨機率限制在 0 到 100。單欄索引 `ix_weather_start_time` 涵蓋預報起始時間。 |
| `user_query` | `user_id`、`location_id`、`query_time` 必填。同一人可多次查詢同一地點。 | `ix_user_query_user_id` 與 `ix_user_query_query_time` 是兩個獨立索引。最近查詢依各地點的最大 `query_time` 排序。 |
| `task` | `county`、`start_time`、`is_success`、`attempt_count`、`records_processed` 必填。`end_time` 與 `error_message` 可空。 | `county` 儲存縣市文字。無法透過外鍵將任務對應到個別地點或某一批預報。 |

上述外鍵都未指定 `ON DELETE CASCADE`。刪除地點前，需處理預設地點、預報與查詢紀錄的參照。刪除使用者前也需處理其查詢紀錄。

### 預報批次與查詢紀錄

`unique_location_time_fetched` 約束涵蓋 `(location_id, start_time, end_time, fetched_at)`。前兩個時間欄位界定預報時段，`fetched_at` 區分擷取批次。同一地點、同一時段可以保留不同批次的預報，四欄完全相同的資料會遭拒。

`app/weather/service.py` 先在有效期限內找出各地點最大的 `fetched_at`，再依地點與該時間取回整批預報，按 `start_time` 排序。維護索引時須留意，`ix_weather_location_start_time` 與 `ix_weather_location_fetched_at` 都已在 `7f11c9b6d545` 移除，四欄唯一約束仍保留。詳見[天氣預報與地點解析](../weather_and_user_domain_services/weather_forecasting_and_location_resolution.md)。

`user_query` 只參照使用者與地點。已知使用者查詢到可識別的地點時，即使沒有新鮮預報，也能留下紀錄。因此查詢次數無法直接代表成功取得預報的次數。詳見[使用者管理與查詢紀錄](../weather_and_user_domain_services/user_management_and_query_history.md)。

## Alembic 如何載入模型與執行遷移

`alembic.ini` 以 `%(here)s/migrations` 定位腳本，透過 `prepend_sys_path = .` 載入專案套件。檔案中的 `sqlalchemy.url` 範例已註解。`migrations/env.py` 會將 `app/core/config.py` 的 `settings.database_url` 寫入執行期設定，並在有設定檔時用 `fileConfig` 載入日誌設定。

```mermaid
flowchart TD
    CLI["Alembic 指令"] --> Ini["讀取 alembic.ini"]
    Ini --> Env["執行 migrations/env.py"]
    Settings["應用程式設定 settings.database_url"] --> Env
    Users["使用者模型 User、UserQuery"] --> Meta["共用結構描述 Base.metadata"]
    Weather["氣象模型 Location、Weather、Task"] --> Meta
    Meta -->|指定為 target_metadata| Env
    Env --> Mode{"是否為離線模式？"}
    Mode -->|是| Offline["以網址和 literal_binds 設定 SQL 輸出"]
    Mode -->|否| Online["以 engine_from_config 和 NullPool 建立連線"]
    Offline --> SQL["在交易區段產生遷移 SQL"]
    Online --> Run["在交易中對 PostgreSQL 執行遷移"]
    Scripts["版本腳本 migrations/versions/"] --> SQL
    Scripts --> Run
```

- **產生版本**時，`migrations/env.py` 匯入 `app/user/models.py` 與 `app/weather/models.py`，讓模型註冊到 `app/core/database.py` 的 `Base.metadata`。`revision --autogenerate` 比對模型與連線資料庫。若新模型放在其他模組，須確認載入路徑，並人工審查產生的差異與角色授權。
- **線上執行**時，`run_migrations_online()` 使用 `sqlalchemy.` 前綴的設定建立引擎，將連線交給 `context.configure()`。`context.run_migrations()` 依版本腳本執行升降版。`NullPool` 讓連線關閉後不留在連線池。
- **離線產生 SQL** 時，`run_migrations_offline()` 設定 `literal_binds=True` 與 `paramstyle="named"`。兩種模式都使用 `context.begin_transaction()`。離線模式仍會載入應用程式設定並執行腳本中的環境變數檢查。跨越建立帳號的版本時，輸出可能含明文密碼，應避免將 SQL 寫入公開日誌或提交到版本庫。

## 版本順序與回滾影響

依 `down_revision` 串接的 12 個版本形成單一路徑。升版從上往下讀，降版則從目前版本反向執行各自的 `downgrade()`。表中的版本識別碼也是 `migrations/versions/` 下的檔名前綴。

| 版本 | 升版變更 | 降版影響 |
| --- | --- | --- |
| `b05ddf47e04e` | 建立 `user`，同時建立 LINE 識別碼的唯一約束與唯一索引。 | 刪除索引與整張使用者表。 |
| `f557a1959851` | 建立 `location`、`weather`，移除重複的 `user_line_user_id_key`，保留唯一索引。 | 重建使用者唯一約束，依序刪除預報與地點表。 |
| `67c6acf6e8df` | 設定角色、連線、資料表與序列權限。 | 撤銷部分權限並嘗試刪除匯入角色，未還原 `CREATEROLE`。 |
| `526d69e2321e` | 撤銷應用程式對 `weather` 的新增、更新、刪除權限，授予查詢權限。 | 對應用程式角色執行 `GRANT ALL ON weather`。 |
| `8fda37b4a59c` | 將預報起始時間單欄索引換成兩個以地點為首的複合索引。 | 移除複合索引並重建單欄索引。 |
| `69db147baaec` | 允許匯入角色新增與更新地點。 | 撤銷這兩項權限。 |
| `7f11c9b6d545` | 新增住家與工作地點外鍵，將預報索引換回單欄索引。 | 重建兩個複合索引，嘗試移除外鍵與兩個偏好欄位。 |
| `cdb5dd844b83` | 建立 `user_query` 及兩個索引。 | 刪除索引與全部查詢紀錄。 |
| `1a4a3abc97f6` | 建立 `task`。 | 刪除全部任務紀錄與資料表。 |
| `8ef96c483fc9` | 設定 `task` 與 `task_id_seq` 權限。 | 撤銷兩個角色的全部任務表權限及匯入角色的任務序列權限。 |
| `d2d7367827f4` | 移除 `weather.created_at` 與 `weather.updated_at`，保留 `fetched_at`。 | 以 `CURRENT_TIMESTAMP` 為預設值重建兩欄，原始時間已遺失。 |
| `bcec2f9b0ea0` | 移除 `user.display_name`。 | 重建可空的 `VARCHAR` 欄位，原始名稱已遺失。 |

**跨版本回滾前需特別檢查兩處。** `7f11c9b6d545` 兩次呼叫 `op.drop_constraint(None, 'user', type_='foreignkey')`，未提供外鍵名稱。應先在隔離資料庫確認能否產生有效的刪除語句。`67c6acf6e8df` 會嘗試刪除即使升版前就存在的匯入角色，且未逐一撤銷序列授權。應先查清角色用途與相依物件，避免刪除共用帳號或因殘留授權而失敗。

## PostgreSQL 角色與授權

`67c6acf6e8df` 的升版腳本用 `os.getenv()` 直接讀取 `POSTGRES_USER`、`POSTGRES_DB`、`WEA_DATA_USER`、`WEA_DATA_PASSWORD`。缺少任一值都會拋出 `ValueError`。執行遷移的帳號須有權變更角色與授權。腳本先賦予 `POSTGRES_USER` 建立角色的能力，僅在匯入角色不存在時建立帳號，已有帳號的密碼不會被更新。

| 授權對象 | 腳本明確執行的操作 |
| --- | --- |
| `WEA_DATA_USER` | 授予資料庫 `CONNECT`、`public` 的 `USAGE`，以及當時該結構描述內所有序列的 `USAGE, SELECT`。 |
| `WEA_DATA_USER` 對 `location`、`weather` | 地點先授予 `SELECT`，後續追加 `INSERT, UPDATE`。預報授予 `SELECT, INSERT, UPDATE, DELETE`。 |
| `POSTGRES_USER` 對 `weather` | 撤銷 `INSERT, UPDATE, DELETE`，授予 `SELECT`。 |
| `wea_data` 對 `task` | 授予 `SELECT, INSERT, UPDATE, DELETE`，另授予 `task_id_seq` 的 `USAGE, SELECT`。 |
| `wea_bot` 對 `task` | 撤銷 `INSERT, UPDATE, DELETE`，授予 `SELECT`。 |

**自訂角色名稱時，先檢查 `8ef96c483fc9`。** 此版本直接使用 `wea_data`、`wea_bot`。若環境變數指定其他名稱，遷移可能因角色不存在而失敗，也可能授權給其他帳號。上表只列腳本直接調整的權限，驗收時還要以實際服務帳號檢查角色繼承、超級使用者身分與既有授權。

## 開發與部署檢查

`Makefile` 將 `APP_SERVICE` 設為 `app`。開發環境的 `docker-compose.dev.yml` 把專案掛載到 `/code`，容器內產生的版本檔會寫回工作目錄。以下操作假設已在專案根目錄啟動開發容器。

1. **確認目標與起點。** 檢查連線指向的資料庫，執行 `docker compose exec app uv run alembic current` 查看已套用版本，再用 `docker compose exec app uv run alembic heads` 查看程式碼的最新版本。
2. **產生與審查差異。** 修改模型後執行 `make revision`。版本訊息由分支名稱與時間組成。檢查 `down_revision`、外鍵名稱、非預期的索引變更、既有資料如何補值及新序列授權。只套用既有版本時略過此步。
3. **驗證升版。** 在隔離資料庫執行 `make migrate`，即 `uv run alembic upgrade head`。再次比對版本，並分別確認匯入端可寫入批次與任務、查詢端可讀取預報並儲存使用者設定。
4. **驗證降版。** 在可重建的資料庫執行 `make rollback`，即 `uv run alembic downgrade -1`，只退一版。核對結構、資料及權限後再升回最新版本。刪欄或刪表前須另備可還原的資料備份。

`Makefile` 的 `make deploy` 會等候 `pg_isready`，再以一次性 `app` 容器執行升版。失敗分支只輸出警告，未明確傳回非零狀態。部署後應核對遷移日誌與資料庫版本，不能單靠指令結束狀態判定成功。容器啟動方式見[容器化與執行環境部署](../release_and_deployment/containerization_and_runtime_deployment.md)，其他開發指令見[建置與專案設定](../development_environment_and_workflow/build_and_project_configuration.md)。
