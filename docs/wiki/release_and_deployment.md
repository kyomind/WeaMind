# 發布與部署總覽

`release_and_deployment` 負責 WeaMind 的版本管理、容器映像檔發布、文件網站部署，以及開發與正式環境的容器配置。正式服務由 k3s 執行，部署清單則由獨立的 `kyomind/weamind-infra` 儲存庫管理。

## 整體架構

```mermaid
flowchart TD
    A["推送 main"] --> B["執行 CI"]
    B -->|檢查通過且提交相符| C["發布 latest 映像檔"]
    A -->|文件路徑有變更| D["部署文件網站"]
    E["手動觸發 Pages"] --> D

    F["推送 v* 版本標籤"] --> G["建立 GitHub Release"]
    F --> H["發布版本映像檔"]
    H -->|部署清單有差異| I["建立或更新 weamind-infra 部署 PR"]
    I -->|合併後由基礎設施端部署| J["k3s 執行 line-bot"]

    C --> K["Docker Compose 開發環境"]
    C --> L["一次性資料庫遷移容器"]
    L -->|更新資料庫結構| M["正式環境 PostgreSQL"]
    J --> M
    J --> N["正式環境 Redis"]
```

發布流程依觸發事件分為三條路徑。

- **開發映像檔**：推送至 `main` 後，通過 CI 且簽出版本相符的提交可更新 `latest`。
- **正式版本**：推送 `v*` 標籤後，獨立建立 GitHub Release 與版本映像檔，並視部署清單差異提出跨儲存庫 PR。
- **文件網站**：指定文件路徑變更或手動觸發時，透過 GitHub Pages 獨立部署。

## 執行環境與部署分工

| 項目 | 開發環境 | 正式環境 |
| --- | --- | --- |
| 應用程式 | Docker Compose | k3s |
| PostgreSQL 與 Redis | Docker Compose | Docker Compose |
| 應用程式映像檔 | `latest`，掛載本機原始碼 | 部署清單指定的完整版本 |
| 資料庫遷移 | 可透過應用程式容器執行 | `make deploy` 使用一次性容器執行 Alembic |

**發布完成與正式上線須分別驗收。** 建立 GitHub Release 後，仍須確認版本映像檔、基礎設施 PR 與叢集狀態。`make deploy` 負責啟動正式資料層及執行資料庫遷移，不會更新 k3s 上的 `line-bot`。遷移使用的 `latest` 也可能與正式服務版本不同。

## 核心元件文件

| 子模組 | 說明 |
| --- | --- |
| [版本發布與自動化發行](release_and_deployment/release_and_publishing_automation.md) | 版本紀錄核可、Git 標籤、GitHub Release、映像檔發布、部署 PR、靜態資源與文件網站部署。 |
| [容器化與執行環境部署](release_and_deployment/containerization_and_runtime_deployment.md) | `Dockerfile` 建置流程、Docker Compose 環境配置、服務連線、資料持久化與正式資料庫遷移。 |
