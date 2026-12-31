# 建置與專案設定

WeaMind 用 `pyproject.toml` 定義 Python 相依套件與檢查規則，用 `uv.lock` 固定解析結果。`Makefile` 提供測試、容器、資料庫遷移與維護指令，`.pre-commit-config.yaml` 則決定 Git 在提交或推送時執行哪些檢查。以下指令都從儲存庫根目錄執行。

## 從設定檔到執行環境

```mermaid
flowchart TD
    P["pyproject.toml 套件需求"] --> U["uv 解析相依套件"]
    U --> L["uv.lock 鎖定版本"]
    L --> D["本機與 CI 執行 uv sync --locked"]
    L --> I["Dockerfile 執行 uv sync --locked --no-dev"]
    D --> V[".venv 包含開發工具"]
    I --> A["應用程式映像檔"]
    P --> R["Ruff、Pyright、pytest 與覆蓋率規則"]
    R --> Q["程式碼檢查與測試"]
    V --> Q
    H[".pre-commit-config.yaml"] -->|使用本機 Pyright| V
    H -->|依各自的 rev 安裝| F["外部掛鉤工具"]
    M["Makefile"] -->|測試與掃描| Q
    M -->|選擇環境設定檔| C["Docker Compose"]
    A -->|發布至 GHCR 後供拉取| C
    S["skills-lock.json"] --> T["開發代理技能來源與版本"]
```

### 建立本機環境

準備 Python 3.12 以上版本、uv 與 Git。使用 `make` 目標需要 Make，呼叫 `scripts/*.sh` 的目標另需 zsh。若要在提交和推送時都執行檢查，請安裝兩個階段的掛鉤。

```sh
uv sync --locked
uv run pre-commit install --hook-type pre-commit --hook-type pre-push
uv run ruff check .
uv run ruff format --check .
uv run pyright
make test
```

`--locked` 會在鎖定檔需要更新時中止。若刻意修改相依套件，執行 `uv lock`、檢閱 `uv.lock` 差異，再以 `uv sync --locked` 同步。若只要升級 Pyright，`make upgrade-pyright` 會依序執行 `uv lock --upgrade-package pyright` 與 `uv sync`。

### 套件與版本的分工

`pyproject.toml` 的 `[project]` 宣告名稱 `WeaMind`、版本 `1.5.1`、說明文件 `README.md` 與 `requires-python = ">=3.12"`。套件的 `>=` 條件是版本下限，實際選用版本查 `uv.lock`。

| 設定位置 | 用途 | 直接相依套件 |
| --- | --- | --- |
| `[project].dependencies` | HTTP 服務、啟動與設定 | `fastapi`、`starlette`、`uvicorn[standard]`、`pydantic-settings` |
| 同上 | LINE 整合、網路請求與監控 | `line-bot-sdk`、`httpx`、`urllib3`、`prometheus-client` |
| 同上 | PostgreSQL、資料庫遷移與 Redis | `sqlalchemy`、`psycopg[binary]`、`alembic`、`redis[hiredis]` |
| `[dependency-groups].dev` | 測試與覆蓋率 | `pytest`、`pytest-asyncio`、`pytest-cov`、`pytest-sugar`、`pytest-timeout`、`coverage`、`httpx2` |
| 同上 | 靜態分析、掛鉤與套件稽核 | `ruff`、`pyright`、`pre-commit`、`bandit`、`pip-audit`、`pip` |

`Dockerfile` 與 `.github/workflows/ci.yml` 的品質檢查工作都採用 `ghcr.io/astral-sh/uv:python3.12-bookworm-slim`。建置時先複製 `pyproject.toml` 和 `uv.lock`，掛載 uv 快取並略過開發群組，再複製其餘原始碼。只修改應用程式時可重用套件層。映像檔將 `/code/.venv/bin` 放在 `PATH` 最前面，清空 `ENTRYPOINT`，由 Compose 指定啟動命令。

`skills-lock.json` 的格式版本為 `2`，另行記錄來自 `mattpocock/skills` 的開發代理技能，例如 `code-review`、`domain-modeling` 和 `tdd`。每項技能都有自己的 `source`、`sourceType`、`skillPath`、`commit` 與 `computedHash`。追查技能變動時應比對該項目的提交與雜湊值。uv 安裝 Python 套件時不使用這份檔案。

## 提交、推送與持續整合

```mermaid
sequenceDiagram
    participant Dev as 開發者
    participant Git as Git 掛鉤
    participant Tools as 檢查工具
    participant CI as GitHub Actions
    Dev->>Git: 提交暫存區變更
    Git->>Tools: 依檔案類型與階段執行掛鉤
    alt 工具改寫檔案或檢查失敗
        Tools-->>Dev: 檢閱差異、修正並重新加入暫存區
    else 檢查通過
        Git-->>Dev: 完成提交
        Dev->>Git: 推送變更
        Git->>Tools: 執行推送階段檢查，含符合條件的 Bandit 掃描
        opt 推送成功且符合工作流程條件
            Git->>CI: 推送至 main 或觸發以 main 為目標的拉取請求事件
            CI->>CI: 分別執行品質檢查與映像檔建置驗證
        end
    end
```

### 掛鉤範圍

`.pre-commit-config.yaml` 依下表順序列出掛鉤。只有 Bandit 明列 `stages: [pre-push]`。其餘掛鉤依各自支援的階段與檔案篩選條件執行。

| 來源與版本 | 檢查或改寫內容 |
| --- | --- |
| `pre-commit-hooks` `v6.0.0` | 檢查合併衝突、除錯敘述、新增的大檔案、Python 語法樹、檔名大小寫衝突及 JSON、TOML、YAML 語法，修正行尾空白與檔尾換行。 |
| `ruff-pre-commit` `v0.14.5` | 先執行 `ruff --fix` 掛鉤，再執行 `ruff-format`。 |
| `uv-pre-commit` `0.9.10` | 透過 `uv-lock` 更新鎖定檔。 |
| `detect-secrets` `v1.5.0` | 以 `.secrets.baseline` 比對，略過 `*.lock`、`*.log`、`migrations/versions/` 與 `tests/` 下的 Python 檔，以及 `static/` 下的 HTML 檔。 |
| `bandit` `1.9.1` | 符合 Python 檔案條件時，帶入 `-c bandit.yaml -r app`。 |
| 本機 `pyright` | Python 檔案觸發後執行 `.venv/bin/pyright`。`pass_filenames: false` 讓工具按專案設定檢查整體範圍。 |

若掛鉤與 CI 結果不同，先比對外部掛鉤的 `rev` 與 `uv.lock`，再確認兩邊檢查的檔案範圍。可用 `uv run pre-commit run --all-files` 重跑提交階段，另加 `--hook-stage pre-push` 檢查推送階段。掛鉤可能改寫檔案，請先檢閱差異。

### 靜態分析與測試規則

- **Ruff** 採用 100 字元行寬與雙引號，排除 `migrations`、`.venv`。規則涵蓋匯入排序、型別註記、Python 語法升級、安全性、例外處理、效能和非同步程式碼，另選用 FastAPI、文件字串及註解掉的程式碼檢查。全域略過 `E402`、`TRY003`、`TRY301`，`tests/*` 再略過 `S101`、`S105`、`S106`、`S107`。
- **Pyright** 使用 `basic` 模式，從根目錄的 `.venv` 解析套件。排除遷移目錄、虛擬環境、`node_modules`、`__pycache__` 與隱藏路徑。
- **pytest** 從 `tests/` 搜尋 `test_*.py`，套用 `-ra --strict-config --strict-markers`，登記 `asyncio` 標記。每個測試逾時上限為 30 秒，警告視為錯誤。
- **覆蓋率** 計算 `app` 的分支覆蓋率，略過 `tests/*` 與 `.venv/*`。報表列出未覆蓋行，另排除符合設定的 `TYPE_CHECKING` 區塊、抽象方法與部分例外分支等。

| 目的 | 指令 | 結果 |
| --- | --- | --- |
| 日常測試 | `make test` | 執行 `uv run pytest`，預設不收集覆蓋率。 |
| 重現 CI 的測試步驟 | `make test-cov` | 執行 `uv run pytest --cov=app --cov-report=xml --cov-report=term-missing`，輸出 `coverage.xml` 與終端機摘要。 |
| 逐檔查看未覆蓋行 | `uv run pytest --cov=app --cov-report=html` | 產生 `coverage_html_report/index.html`。 |
| 掃描應用程式 | `make security-bandit` | 依 `bandit.yaml` 掃描 `app`，寫入 `security-reports/bandit-report.json`。 |
| 稽核環境套件 | `make security-audit` | 以 `pip-audit` 寫入 `security-reports/pip-audit-report.json`。 |
| 依序執行兩項掃描 | `make security-all` | 先執行 Bandit，再執行套件稽核。任一步驟回傳非零狀態時，Make 預設停止，後續報表可能尚未更新。 |

`.github/workflows/ci.yml` 的 `code-quality-check` 依序執行 Ruff 檢查、格式驗證、Pyright、Bandit、`pip-audit` 與覆蓋率測試。`docker-build-validate` 獨立以 Buildx 建置並載入測試映像檔。報表上傳條件與其他掃描見[持續整合與安全檢查](../software_quality_and_security_assurance/continuous_integration_and_security.md)。

## 容器與資料庫操作

`Makefile` 將 `docker-compose.yml` 與環境專用檔案合併。共用設定從 `.env` 提供 `app` 和 `db` 的環境變數，三個服務都使用外部網路 `wea-net`。啟動前須備妥這兩項資源。

| 環境 | 指令 | 行為與影響 |
| --- | --- | --- |
| 開發 | `make dev-up` | 加入 `docker-compose.dev.yml`，以 `up --build -d` 啟動服務。原始碼掛載至 `/code`，Uvicorn 以 `--reload` 執行 `app.main:app`，容器的 `/code/.venv` 使用獨立磁碟區 `app-venv-dev`。 |
| 開發 | `make clean` | 執行 `down -v`，**刪除開發環境的虛擬環境、PostgreSQL 與 Redis 磁碟區**。若要保留資料，使用 `docker compose -f docker-compose.yml -f docker-compose.dev.yml down`。 |
| 正式 | `make setup-prod` | 建立 `wea-db-data-prod`，嘗試建立 `wea-net`。仍須另備外部磁碟區 `wea-redis-data-prod` 與主機檔案 `/etc/weamind/redis/users.acl`。 |
| 正式 | `make up`、`make down` | 加入 `docker-compose.prod.yml`，以前景模式啟動或停止並移除容器。預設只啟動資料層，`app` 需要啟用同名設定檔。 |
| 正式 | `make deploy` | 更新資料層並用一次性 `app` 容器執行遷移。正式應用程式由 k3s 執行。 |

**修改相依套件後，單跑 `make dev-up` 無法驗證本機映像檔建置。** 共用設定指定 `ghcr.io/kyomind/weamind:latest`，兩份環境設定都沒有 `build:`。即使命令含有 `--build`，Compose 也沒有本機建置來源。要驗證 `Dockerfile`，可在根目錄執行 `docker buildx build --file Dockerfile --tag weamind-ci-test:local --load .`。這個測試標籤不會自動取代 Compose 使用的映像檔。

### 部署時如何判斷遷移結果

```mermaid
flowchart TD
    A["make deploy"] --> B["拉取 db 與 redis 映像檔並在背景啟動資料層"]
    B --> C{"pg_isready 確認 PostgreSQL 可用？"}
    C -->|否| D["等待 2 秒"]
    D --> C
    C -->|是| E["啟用 app 設定檔並拉取映像檔"]
    E --> F["一次性容器執行 uv run alembic upgrade head"]
    F --> G{"遷移成功？"}
    G -->|是| H["輸出遷移完成訊息"]
    G -->|否| I["保留運行中的資料層並輸出警告"]
```

`Makefile` 用 `pg_isready -U wea_bot -d weamind -q` 輪詢，沒有設定等待上限。若卡在等待階段，先檢查 `db` 的啟動紀錄。遷移失敗分支只印出警告，沒有明確回傳非零狀態，因此 **Make 結束碼為零仍可能代表遷移未完成**。應核對遷移輸出與目標資料庫的 Alembic 版本，再判斷能否繼續部署。

### 在執行中的容器操作 Alembic

下列三個目標直接呼叫 `docker compose exec $(APP_SERVICE)`，預設 `APP_SERVICE=app`，沒有帶入上述環境專用的 `-f` 參數。執行前先確認目前 Compose 專案、運行中的服務及連線資料庫。正式環境預設沒有常駐的 Compose `app` 容器。

| 指令 | 容器內的動作 |
| --- | --- |
| `make revision` | 執行 `uv run alembic revision --autogenerate`，以目前 Git 分支與 `YYYYMMDD_HHMMSS` 組成訊息。檢閱產生的遷移檔後再套用。 |
| `make migrate` | 執行 `uv run alembic upgrade head`，套用至最新修訂。 |
| `make rollback` | 執行 `uv run alembic downgrade -1`，回退一個修訂。先檢查該修訂的 `downgrade` 是否會刪除資料。 |

詳見[容器化與執行環境部署](../release_and_deployment/containerization_and_runtime_deployment.md)及[資料庫結構與遷移](../shared_application_and_persistence_foundation/database_schema_and_migrations.md)。

## 其他維護指令

| 工作 | Make 目標與注意事項 |
| --- | --- |
| 工作樹 | `make worktree-add`、`make worktree-list`、`make worktree-remove` 分別新增、列出、移除工作樹。`make worktree-clean` 透過 `scripts/worktree_clean.sh` 執行 `git worktree prune`，清理過期引用。 |
| 本機分支 | **`make check` 只預覽分支清理**。先檢視清單再決定是否執行 `make prune`。`scripts/cleanup_local_branches.sh` 跳過目前分支，對缺少同名 `origin` 遠端引用的其他本機分支執行 `git branch -D`，包含未推送的新分支。 |
| 分支文件 | `make export-docs` 呼叫 `scripts/export_branch_docs.sh`。`make clean-docs` 呼叫 `scripts/clean_docs.sh`，會刪除 `docs/` 頂層符合清理條件的檔案，保留 `Architecture.md`、`Example.md`、`Todo.md` 與子目錄。詳見[儲存庫與開發工具](repository_and_development_tooling.md)。 |
| 提示詞索引 | 新增、刪除 `.github/prompts/*.prompt.md` 或修改 `description:` 後，執行 `make update-prompt-index`。目標會讀取每個檔案的第一筆描述並覆寫 `.github/prompts/index.md`，請連同來源一起提交。 |
| 靜態資源 | `make update-liff-version` 與 `make update-static-version` 分別呼叫 `scripts/update_liff_version.sh`、`scripts/update_static_pages_version.sh`。詳見[靜態資源版本管理](../release_and_deployment/release_and_publishing_automation/release_and_publishing_automation_static_assets.md)。 |
| 版本發布 | `make changelog-help`、`make changelog-status` 查看說明與狀態，`make changelog-prepare` 整理提交資料。依 `.github/prompts/release.prompt.md` 確認變更紀錄後才執行 `make changelog-release VERSION=x.y.z`。`scripts/changelog.sh` 會建立提交、標籤並推送。詳見[版本管理與發布](../release_and_deployment/release_and_publishing_automation/release_and_publishing_automation_versioning.md)。 |
| LINE 圖文選單 | `make upload-list` 列出選單，`make upload IMAGE=path/to/rich_menu.png` 建立並設為預設選單，`make upload-delete ID=rich_menu_id` 刪除指定選單。後兩項會修改遠端狀態，缺少必要參數時直接失敗。詳見[LINE 機器人維運](../user_interaction_and_line_integration/line_bot_operations.md)。 |
