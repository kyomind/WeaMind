# 開發環境與工作流程

WeaMind 透過統一的專案設定、相依套件管理與自動化腳本，讓開發者能夠建立一致的開發環境、執行程式碼品質檢查，並管理多分支開發與文件維護工作。

## 模組架構

本模組涵蓋建置與專案設定、版本庫與開發工具兩個部分。`Makefile` 提供共用的操作入口，整合測試、容器管理、資料庫遷移及版本庫維護指令。

```mermaid
flowchart TD
    D["開發者"] --> M["Makefile"]
    D --> G["Git 提交與推送"]

    subgraph A["建置與專案設定"]
        P["pyproject.toml"] --> U["uv 相依套件管理"]
        L["uv.lock"] --> U
        U --> V["本機虛擬環境"]
        V --> Q["程式碼檢查與測試"]
        P --> Q
        H["Git 掛鉤設定"] --> K["提交與推送檢查"]
        C["Docker Compose"] --> S["容器與資料庫管理"]
    end

    subgraph B["版本庫與開發工具"]
        Z["scripts/ 下的 zsh 腳本"]
        Z --> W["工作樹管理"]
        Z --> F["本機分支預覽與清理"]
        Z --> E["文件匯出與清理"]
    end

    M --> Q
    M --> C
    M --> Z
    G --> H
```

## 核心元件

| 元件 | 主要職責 | 核心檔案 |
| --- | --- | --- |
| [建置與專案設定](development_environment_and_workflow/build_and_project_configuration.md) | 管理 Python 相依套件、靜態分析、測試規則、Git 掛鉤、容器環境與資料庫遷移。 | `pyproject.toml`、`uv.lock`、`Makefile`、`.pre-commit-config.yaml` |
| [版本庫與開發工具](development_environment_and_workflow/repository_and_development_tooling.md) | 管理 Git 工作樹、預覽與清理本機分支，以及匯出和清理分支文件。 | `Makefile`、`scripts/*.sh` |

## 日常開發流程

```mermaid
flowchart LR
    A["同步相依套件"] --> B["建立或切換工作樹"]
    B --> C["修改程式碼"]
    C --> D["靜態分析與測試"]
    D --> E{"檢查通過？"}
    E -->|否| C
    E -->|是| F["提交與推送"]
    F --> G["Git 掛鉤檢查"]
    G -->|失敗| C
    G -->|通過且符合觸發條件| H["持續整合驗證"]
```

開發環境需要 Python 3.12 以上版本、uv 與 Git。使用 `Makefile` 需要 Make，執行維護腳本另需 zsh。

| 工作 | 常用指令 |
| --- | --- |
| 同步開發環境 | `uv sync --locked` |
| 啟動開發容器 | `make dev-up` |
| 執行程式碼檢查 | `uv run ruff check .`、`uv run pyright` |
| 執行測試與收集覆蓋率 | `make test`、`make test-cov` |
| 管理工作樹 | `make worktree-add`、`make worktree-list`、`make worktree-remove` |
| 預覽本機分支清理清單 | `make check` |
| 匯出分支文件 | `make export-docs` |

## 操作注意事項

- **相依套件一致性**：本機與持續整合環境共用 `uv.lock`，應用程式映像檔建置時則略過開發套件。
- **分支清理**：`make prune` 會強制刪除缺少同名 `origin` 參照的其他本機分支，可能包含尚未推送的變更。執行前應先用 `make check` 核對清單。
- **資料與文件保留**：`make clean` 會刪除開發環境的資料磁碟區，`make clean-docs` 則會刪除符合條件的文件。執行前應確認需要保留的內容已妥善保存。
