# 共用應用程式與資料持久化基礎

本模組為 WeaMind 提供共用的應用程式基礎設施與資料庫管理機制，讓 FastAPI 路由、LINE 事件處理器及各領域服務能使用一致的設定、身分驗證與資料存取方式，並透過 Alembic 管理查詢服務與氣象資料匯入服務共用的 PostgreSQL 資料庫。

## 模組架構

本模組分為兩個核心部分。`app/core` 負責應用程式執行期間的共用功能，`migrations/` 負責資料庫結構與權限的版本管理。兩者共用資料庫連線設定與 SQLAlchemy 模型定義。

```mermaid
flowchart TD
    API["FastAPI 路由"] --> Core
    LINE["LINE 事件處理器"] --> Core
    Service["天氣與使用者服務"] --> Core

    subgraph Core["核心基礎設施 app/core"]
        Config["環境設定與日誌"]
        Auth["LIFF 身分驗證"]
        Admin["行政區比對"]
        Lock["短時間防重複處理"]
        DB["SQLAlchemy 引擎與工作階段"]
        Base["模型基底 Base"]
    end

    Auth --> LineAPI["LINE API"]
    Admin --> Static["臺灣行政區靜態資料"]
    Lock --> Redis["Redis"]
    DB --> PG["PostgreSQL"]

    subgraph Migration["資料庫結構與遷移"]
        Env["Alembic 遷移環境"]
        Versions["資料庫版本腳本"]
        Env --> Versions
    end

    Config -->|提供連線設定| Env
    Base -->|提供 Base.metadata| Env
    Versions -->|管理結構與授權| PG
    ETL["氣象資料匯入服務 weamind-data"] -->|寫入地點、預報與任務紀錄| PG
```

## 資料存取與服務分工

`line-bot` 與 `weamind-data` 透過共用資料庫交換氣象資料，各自負責不同的讀寫操作。

```mermaid
flowchart LR
    ETL["氣象資料匯入服務 weamind-data"]
    Bot["查詢服務 line-bot"]

    subgraph PG["共用 PostgreSQL 資料庫"]
        Location["地點 location"]
        Weather["天氣預報 weather"]
        Task["匯入任務 task"]
        User["使用者 user"]
        Query["查詢紀錄 user_query"]
    end

    ETL -->|維護| Location
    ETL -->|寫入| Weather
    ETL -->|記錄執行結果| Task
    Location -->|提供地點資料| Bot
    Weather -->|提供預報資料| Bot
    Bot -->|管理地點偏好| User
    Bot -->|儲存查詢紀錄| Query
    User -->|提供預設地點| Bot
    Query -->|提供最近查詢地點| Bot
```

核心基礎設施提供資料庫工作階段，交易的提交與回滾由呼叫端管理。變更共用資料表時，需同步檢查匯入端的寫入方式、查詢端的讀取條件及資料庫角色權限。

## 核心元件文件

| 元件 | 主要職責 | 主要路徑 |
| --- | --- | --- |
| [核心基礎設施](shared_application_and_persistence_foundation/core_infrastructure.md) | 環境設定、日誌、資料庫工作階段、LIFF 身分驗證、行政區比對與 Redis 防重複處理 | `app/core/` |
| [資料庫結構與遷移](shared_application_and_persistence_foundation/database_schema_and_migrations.md) | 資料表關聯、索引與約束、Alembic 版本管理、PostgreSQL 角色授權及升降版驗證 | `migrations/`、`alembic.ini` |
