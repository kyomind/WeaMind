# 容器化與執行環境部署

WeaMind 用 `Dockerfile` 封裝 FastAPI 服務與 Python 相依套件。開發時，Docker Compose 同時執行應用程式、PostgreSQL 和 Redis。正式環境則由 k3s 執行常駐的 `line-bot`，Compose 預設只管理資料層，執行資料庫遷移時才另外建立應用程式容器。

## 執行架構與資料流

`docker-compose.yml` 定義共用映像檔、網路和連接埠。啟動時先載入這份檔案，再疊加 `docker-compose.dev.yml` 或 `docker-compose.prod.yml`。下圖的開發與正式環境是兩種替代配置，實際資料各自存放。

```mermaid
flowchart TB
    subgraph Dev["開發環境"]
        Client["本機用戶端"] -->|主機連接埠 8000| App["Compose 應用程式"]
        App -->|查詢天氣與讀寫使用者資料| Db["PostgreSQL 服務 db"]
        App -->|取得與釋放處理鎖| Cache["Redis 服務 redis"]
    end
    subgraph Prod["正式環境"]
        Line["LINE 平台"] -->|傳送事件| Bot["k3s 上的 line-bot"]
        Bot -->|查詢天氣與讀寫使用者資料| Pg["Compose 管理的 PostgreSQL"]
        Bot -->|使用憑證存取處理鎖| R["Compose 管理的 Redis"]
        Job["一次性遷移容器"] -->|更新結構與權限| Pg
        Data["外部天氣資料匯入服務"] -->|寫入預報| Pg
    end
```

天氣資料由獨立的 `weamind-data` 匯入 PostgreSQL，Bot 直接查詢資料庫。Redis 用於避免重複處理特定請求，連線失敗時處理鎖允許請求繼續。詳見 `docs/Architecture.md` 與[共用基礎設施](../shared_application_and_persistence_foundation/core_infrastructure.md)。

### 服務與連線位置

| 服務 | 共用映像檔 | Compose 網路內 | 主機發布位置 |
| --- | --- | --- | --- |
| `app` | `ghcr.io/kyomind/weamind:latest` | `app:8000` | 常駐容器使用 `8000:8000` |
| `db` | `postgres:17.5-bookworm` | `db:5432` | `5433:5432` |
| `redis` | `redis:8.2.8-bookworm` | `redis:6379` | 開發環境未發布，正式環境為 `10.0.0.2:6379:6379` |

三個服務共用外部網路 `wea-net`，啟動前須先建立。從主機連 PostgreSQL 用 `5433`，從同一網路的應用程式連線則用 `db:5432`。表中的服務名稱適用於 Compose 網路，k3s 的連線設定由 `weamind-infra` 管理。兩套配置都會占用主機的 `5433`，容器名稱不同仍無法在同一主機上直接並行。

`app` 和 `db` 都從 `.env` 載入環境變數。`app/core/config.py` 的 `Settings` 優先使用 `DATABASE_URL`，未指定時才以 `POSTGRES_*` 組合連線網址。`REDIS_URL` 預設為 `redis://redis:6379/0`，正式環境須配合 Redis 存取控制清單設定驗證資訊。

## 映像檔如何建置與啟動

```mermaid
flowchart LR
    Base["Python 3.12 與 uv 基底映像檔"] --> Sync["安裝鎖定版本的執行期套件"]
    Lock["pyproject.toml 與 uv.lock"] --> Sync
    Sync --> Copy["複製應用程式至 /code"]
    Copy --> Image["設定執行路徑並清空進入點"]
    Image -->|載入開發設定| Dev["以 Uvicorn 自動重新載入"]
    Image -->|執行遷移指令| Task["以 Alembic 更新資料庫"]
```

1. `Dockerfile` 使用 `ghcr.io/astral-sh/uv:python3.12-bookworm-slim`，工作目錄為 `/code`。`UV_COMPILE_BYTECODE=1` 啟用位元組碼預編譯，`UV_LINK_MODE=copy` 讓 uv 以複製方式安裝套件。
2. 先複製 `pyproject.toml` 和 `uv.lock`，掛載 `/root/.cache/uv` 作為建置快取，再執行 `uv sync --locked --no-dev`。若鎖定檔需要更新，建置會失敗。只改應用程式碼時可沿用相依套件層。
3. `COPY . /code` 複製其餘建置內容。`.dockerignore` 排除本機的 `.env`、`.venv` 和 `tests/` 等項目。`PATH` 優先搜尋 `/code/.venv/bin`，因此可直接執行 `pyproject.toml` 宣告的 `uvicorn[standard]` 所提供的 `uvicorn`。
4. `ENTRYPOINT []` 清空基底映像檔的進入點。`Dockerfile` 未指定應用程式啟動命令，兩份環境設定各自提供 `command`，一次性工作還能覆寫它。

**映像檔來源會影響除錯。** 三份 Compose 檔案均未宣告 `build`，所以 `Makefile` 的 `make dev-up` 和 `make up` 即使帶有 `--build`，也不會依本機 `Dockerfile` 重建 `app`。`.github/workflows/publish-ghcr.yml` 發布 `latest`，`.github/workflows/publish-release.yml` 另行發布版本標籤。詳見[映像檔發布與部署版本更新](release_and_publishing_automation/release_and_publishing_automation_images.md)。

## 開發與正式環境的差異

兩套設定皆以 `uvicorn app.main:app --host 0.0.0.0 --port 8000` 啟動 Compose 的網頁服務。下表的正式環境參數只適用於明確啟用的 Compose 服務，k3s 的工作程序數須查閱叢集設定。

| 項目 | `docker-compose.dev.yml` | `docker-compose.prod.yml` |
| --- | --- | --- |
| 預設服務 | `app`、`db`、`redis` | `db`、`redis`，另以 `--profile app` 啟用 `app` |
| 容器名稱 | `wea-app-dev`、`wea-db-dev`、`wea-redis-dev` | `wea-app-prod`、`wea-db-prod`、`wea-redis-prod` |
| 應用程式環境 | `ENV=development` | `ENV=production` |
| Uvicorn 參數 | `--reload` | `--workers 2 --proxy-headers --loop uvloop --http httptools` |
| 程式與日誌 | `.:/code`、`app-venv-dev:/code/.venv`、`./logs:/code/logs` | 使用映像檔內的程式與虛擬環境，只掛載 `./logs:/code/logs` |
| PostgreSQL 的 `/var/lib/postgresql/data` | `wea-db-data-dev` | 外部磁碟區 `wea-db-data-prod` |
| Redis 的 `/data` | `wea-redis-data-dev` | 外部磁碟區 `wea-redis-data-prod` |
| 重新啟動策略 | 未指定 | 三個服務均設為 `restart: always` |

### 開發時更新程式與套件

在專案根目錄備妥 `.env` 和 `wea-net` 後，執行 `make dev-up` 於背景啟動服務。專案目錄掛載到 `/code` 後，本機原始碼會覆蓋映像檔內的程式。再將獨立磁碟區掛到 `/code/.venv`，就能避免容器誤用本機虛擬環境中指向主機路徑的執行檔。

程式變更可由 `--reload` 載入，套件變更則需另行同步。若更新 `uv.lock` 後仍載入舊版套件，可在執行中的開發容器同步，再重新啟動 `app`。

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app uv sync --locked --no-dev
docker compose -f docker-compose.yml -f docker-compose.dev.yml restart app
curl -fsS http://localhost:8000/health
```

`app/main.py` 的 `GET /health` 固定回傳 `{"status":"ok"}`，只能確認應用程式能回應。共用設定的 `depends_on` 控制啟動順序，未等待資料服務就緒。若查詢失敗，仍須分別檢查 PostgreSQL 和 Redis。

若要停止並保留開發資料，使用 `docker compose -f docker-compose.yml -f docker-compose.dev.yml down`。**`make clean` 會執行 `down -v`，一併移除開發用虛擬環境、PostgreSQL 和 Redis 的具名磁碟區。**

## 正式資料層部署

### 啟動前檢查

- `Makefile` 的 `make setup-prod` 只建立 `wea-db-data-prod` 並嘗試建立 `wea-net`。另須確認 `wea-redis-data-prod` 已存在。若是既有環境，先核對兩個外部磁碟區對應的資料。
- 主機須能綁定 `10.0.0.2:6379`。依 `redis/README.md` 準備主機檔案 `/etc/weamind/redis/users.acl`。Compose 將它唯讀掛載至 `/usr/local/etc/redis/users.acl`，由 `redis-server --aclfile /usr/local/etc/redis/users.acl` 載入。`create_host_path: false` 使來源缺失時直接報錯。
- 核對遷移用的 `.env`、目標資料庫與預期版本。`make deploy` 拉取的是 `latest`，可能與 k3s 正在執行的版本不同。

### `make deploy` 的執行順序

```mermaid
sequenceDiagram
    participant M as 部署指令
    participant C as Docker Compose
    participant D as PostgreSQL
    participant A as 一次性應用程式容器
    M->>C: 拉取 db 與 redis 映像檔並在背景啟動資料層
    loop 每隔兩秒重試直到資料庫接受連線
        M->>D: 在 db 容器執行 pg_isready -U wea_bot -d weamind -q
        D-->>M: 回傳就緒狀態
    end
    M->>C: 使用 app 設定檔拉取 latest
    C->>A: 執行 uv run alembic upgrade head
    A->>D: 套用尚未執行的遷移
    A-->>C: 回傳結束狀態並由 Compose 移除容器
    alt 遷移成功
        C-->>M: 顯示部署完成
    else 遷移失敗
        C-->>M: 顯示警告並保留已啟動的資料層
    end
```

`Makefile` 使用 `--profile app run --rm --no-deps app uv run alembic upgrade head` 覆寫 Uvicorn 命令，沿用已啟動的資料層。這個步驟不會更新 k3s 上的應用程式。若只需以前景模式啟動正式資料層，可用 `make up`，停止則用 `make down`。

**驗收時要確認遷移結果。** 等待 PostgreSQL 的迴圈未設逾時，也未檢查 Redis。若遷移失敗，`Makefile` 的失敗分支只印出警告，仍可能回傳成功狀態。可用下列命令比對目標資料庫的目前版本與同一映像檔內的最新遷移版本，再依[資料庫結構與遷移](../shared_application_and_persistence_foundation/database_schema_and_migrations.md)排查差異。

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app run --rm --no-deps app uv run alembic current
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile app run --rm --no-deps app uv run alembic heads
```
