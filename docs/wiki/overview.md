# WeaMind 專案總覽

WeaMind 是以 FastAPI 建構的 LINE 天氣查詢服務，讓使用者透過文字、分享位置或圖文選單查詢臺灣各行政區的天氣預報，並提供個人化地點設定與最近查詢功能。

本儲存庫負責 `line-bot` 應用程式、公開天氣預報 API、LIFF 地點設定頁面、資料庫結構管理，以及相關的開發、測試與發布流程。

## 主要功能

- **天氣查詢**：解析地名或經緯度，取得對應行政區的最新可用預報。
- **個人化設定**：透過 LIFF 設定住家與公司地點，方便快速查詢。
- **最近查詢**：記錄使用者查詢過的地點，提供快捷選項。
- **公開預報 API**：支援縣市與多個行政區查詢，供天氣地圖使用。

## 系統架構

WeaMind 將使用者互動、領域服務與資料存取分層處理。LINE 機器人與天氣地圖共用預報查詢服務，氣象資料則由獨立的 `weamind-data` 定期更新。

```mermaid
flowchart TD
    U["LINE 使用者"] -->|文字、分享位置、圖文選單| L["LINE 平台"]
    U -->|設定住家與公司| F["LIFF 地點設定頁面"]
    M["天氣地圖"] -->|GET /weather/forecasts| API

    subgraph App["WeaMind 查詢服務 line-bot"]
        W["LINE Webhook 與事件處理"]
        API["公開天氣預報 API"]
        UA["使用者設定 API"]
        T["地點解析與天氣預報服務"]
        S["使用者管理與查詢紀錄"]
        P["天氣呈現與訊息傳送"]
        C["共用基礎設施與資料存取"]

        W --> T
        W --> S
        API --> T
        UA --> S
        T -->|查詢結果| P
        W -->|操作提示| P
        T --> C
        S --> C
        W --> C
    end

    L -->|POST /line/webhook| W
    F -->|POST /users/locations| UA
    P -->|LINE Messaging API| L
    L -->|顯示回覆| U

    C -->|讀寫資料| DB["PostgreSQL"]
    C -->|防止短時間重複處理| R["Redis"]
    ETL["外部氣象資料匯入服務 weamind-data"] -->|定期更新地點與預報| DB
```

### 天氣查詢流程

使用者發起查詢後，系統先確認地點，再讀取最新可用預報，最後將結果轉換為適合 LINE 顯示的訊息。

```mermaid
sequenceDiagram
    actor U as 使用者
    participant L as LINE 平台
    participant W as Webhook 事件處理器
    participant S as 天氣與使用者服務
    participant D as PostgreSQL
    participant P as 訊息呈現與傳送

    U->>L: 輸入地名、分享位置或操作選單
    L->>W: 傳送 Webhook 事件
    W->>W: 驗證簽章並安排背景處理
    W-->>L: 回傳 HTTP 200
    W->>S: 發起天氣查詢
    S->>D: 比對行政區或讀取預設地點
    D-->>S: 回傳地點資料

    alt 已確定單一地點
        S->>D: 查詢最新可用預報
        D-->>S: 回傳預報資料
        opt 已找到使用者帳號
            S->>D: 嘗試寫入查詢紀錄
        end
        S-->>W: 回傳預報或無預報結果
    else 地點尚未確定
        S-->>W: 回傳候選地點或設定提示
    end

    W->>P: 建立回覆內容
    P->>L: 透過 LINE Messaging API 傳送訊息
    L-->>U: 顯示查詢結果
```

Webhook 回傳 HTTP 200 僅代表請求已受理，背景事件處理與訊息傳送結果須分別確認。

## 儲存庫與外部服務分工

| 儲存庫 | 主要職責 |
| --- | --- |
| `WeaMind` | 提供天氣查詢、LINE 互動、使用者管理、資料庫遷移與應用程式發布。 |
| `weamind-data` | 擷取氣象資料，定期更新共用 PostgreSQL 中的地點與預報資料。 |
| `weamind-infra` | 管理正式環境的 Kubernetes 部署清單與應用程式版本。 |

`line-bot` 直接讀取 PostgreSQL 中的預報資料。當資料庫缺少可用預報時，服務不會即時向外部氣象來源補抓資料。

## 核心模組

| 模組 | 主要程式位置 | 職責 |
| --- | --- | --- |
| [使用者互動與 LINE 整合](user_interaction_and_line_integration.md) | `app/line/`、`static/liff/`、`scripts/` | Webhook 事件處理、訊息呈現與傳送、LIFF 地點設定及圖文選單維運。 |
| [天氣與使用者領域服務](weather_and_user_domain_services.md) | `app/weather/`、`app/user/` | 地點解析、預報查詢、使用者管理與查詢紀錄。 |
| [共用應用程式與資料持久化基礎](shared_application_and_persistence_foundation.md) | `app/core/`、`migrations/` | 環境設定、身分驗證、資料庫連線、Redis 防重複處理與 Alembic 遷移。 |
| [軟體品質與安全保障](software_quality_and_security_assurance.md) | `.github/workflows/`、`scripts/` | 持續整合、安全掃描、效能測試與事件診斷。 |
| [發布與部署](release_and_deployment.md) | `Dockerfile`、`docker-compose*.yml`、`.github/workflows/` | 版本管理、容器映像檔發布、文件網站與正式環境部署。 |
| [開發環境與工作流程](development_environment_and_workflow.md) | `pyproject.toml`、`Makefile`、`scripts/` | 相依套件管理、開發環境、程式碼檢查與版本庫維護。 |

## 建置、測試與部署

專案使用 Python 3.12 以上版本，以 uv 管理相依套件，透過 Docker Compose 建立包含應用程式、PostgreSQL 與 Redis 的開發環境。

| 工作 | 指令或執行方式 |
| --- | --- |
| 同步相依套件 | `uv sync --locked` |
| 啟動開發環境 | `make dev-up` |
| 程式碼品質檢查 | `uv run ruff check .` |
| 型別檢查 | `uv run pyright .` |
| 執行測試 | `make test` |
| 測試與覆蓋率統計 | `make test-cov` |

GitHub Actions 負責自動化測試、安全檢查與 Docker 映像檔建置驗證。應用程式透過 `Dockerfile` 封裝，依 Git 分支與版本標籤觸發不同的發布流程。

```mermaid
flowchart TD
    A["推送至 main"] --> B["持續整合與建置驗證"]
    B -->|檢查通過且提交相符| C["發布 latest 映像檔"]
    C --> D["Docker Compose 開發環境"]

    E["推送 v* 版本標籤"] --> F["建立 GitHub Release"]
    E --> G["發布正式版本映像檔"]
    G -->|部署清單有差異| H["建立或更新 weamind-infra 部署 PR"]
    H -->|合併後部署| I["k3s 執行 line-bot"]

    J["執行 make deploy"] --> K["啟動正式資料層與執行資料庫遷移"]
    K --> L["PostgreSQL 與 Redis"]
    I -->|連線使用| L

    A -->|指定文件路徑有變更| N["部署 GitHub Pages 文件網站"]
```

正式環境的 `line-bot` 由 k3s 執行，PostgreSQL 與 Redis 則由 Docker Compose 管理。`make deploy` 負責正式資料層與資料庫遷移，應用程式版本更新由 `weamind-infra` 的部署流程完成。

詳細設定與操作方式請參閱[開發環境與工作流程](development_environment_and_workflow.md)、[軟體品質與安全保障](software_quality_and_security_assurance.md)及[發布與部署](release_and_deployment.md)。
