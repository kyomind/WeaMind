# 版本發布與自動化發行

WeaMind 的發布流程有三個入口。推送到 `main` 後，通過 CI 的提交可更新開發用的 `latest` 映像檔。推送 `v*` 標籤會建立 GitHub Release、發布版本映像檔，並向 `kyomind/weamind-infra` 提出部署變更。文件網站則依路徑變更或手動觸發獨立部署。

## 事件與產物

```mermaid
flowchart TD
    A["本機核可版本紀錄後發布"] --> B["推送 main"]
    A --> C["推送 v1.0.7 標籤"]
    B --> D["執行 CI"]
    D --> E{"推送檢查成功且簽出版本相符？"}
    E -->|是| F["發布 latest"]
    E -->|否| G["略過映像檔發布"]
    C --> H["建立 GitHub Release 與自動說明"]
    C --> I["發布 1.0.7、1.0、1 映像檔標籤"]
    I --> J["比對部署清單並視差異建立或更新 PR"]
    B -->|文件路徑有變更| K["部署架構圖與維基"]
    L["手動觸發 Pages"] --> K
```

以 `v1.0.7` 為例，兩個標籤工作流程各自啟動，沒有互相等待，也沒有等待 `main` 的 CI。看到 GitHub Release 只能確認發行頁面已建立。要判斷服務是否已更新，還要追蹤版本映像檔、基礎設施 PR 和叢集狀態。

## 元件與維護入口

| 子模組 | 啟動方式與責任 |
| --- | --- |
| [版本管理與 GitHub Release](release_and_publishing_automation/release_and_publishing_automation_versioning.md) | `Makefile` 呼叫 `scripts/changelog.sh` 收集提交。核可後更新專案版本與鎖定檔、建立附註標籤並推送。`auto-release.yml` 依標籤建立發行頁。 |
| [容器映像檔發布與部署版本更新](release_and_publishing_automation/release_and_publishing_automation_images.md) | `publish-ghcr.yml` 比對簽出的 `main` 與通過 CI 的提交，決定是否更新 `latest`。`publish-release.yml` 從標籤獨立建置版本映像檔，再由 `scripts/open_infra_version_pr.sh` 提出完整版本的部署變更。 |
| [靜態資源版本更新與文件網站部署](release_and_publishing_automation/release_and_publishing_automation_static_assets.md) | `pages.yml` 將 `docs/wiki` 複製到 `docs/site/wiki` 後發布整個網站。`make update-liff-version` 與 `make update-static-version` 只修改本機的應用程式靜態檔案，需隨映像檔部署。 |

## 從草稿到推送

在專案根目錄的乾淨 `main` 分支執行 `make changelog-status` 和 `make changelog-prepare VERSION=1.0.7`，再依提交內容撰寫 `CHANGELOG.md`。依 `.github/prompts/release.prompt.md`，先展示未提交的差異與取捨依據，等使用者明確核可。核可後再次比對草稿，並確認本機與 `origin` 的標籤差異都在授權範圍內。

**`make changelog-release VERSION=1.0.7` 會直接推送。** 腳本執行的 `git push origin main --tags` 會一併推送其他本機標籤。若推送中斷，先比對本機與遠端的提交和標籤，再決定要補做哪一步。

## 發布後如何驗收

依 `.github/prompts/release.prompt.md`，維護者應分別查證下列結果。以 `v1.0.7` 為例，可從儲存庫根目錄執行表中的唯讀命令。

| 要確認的結果 | 查證方式 | 判讀重點 |
| --- | --- | --- |
| 主分支檢查 | `gh run list --branch main` | 對照發布提交的 SHA，確認 CI 與 CodeQL 都成功。兩者是發布後的驗收項目，只有 CI 會觸發 `latest` 發布。 |
| 發行頁面 | `gh release view v1.0.7` | 核對標籤與發行說明。GitHub 自動產生的說明可能與人工核可的 `CHANGELOG.md` 不同。 |
| 版本映像檔 | `docker buildx imagetools inspect ghcr.io/kyomind/weamind:1.0.7` | 確認完整版本包含 `linux/amd64` 和 `linux/arm64`。單看 `latest` 無法判定指定版本是否存在。 |
| 部署變更 | `gh pr list --repo kyomind/weamind-infra --head bump-weamind-1.0.7 --state all` | 核對 PR 中的目標映像檔與合併狀態。建立 PR 後仍須由基礎設施端完成部署。 |

若 `Open infra version PR` 失敗，先確認前一步是否已推送映像檔，再檢查跨儲存庫權限。若日誌顯示 `No manifest change detected. Skipping PR creation.`，請查看 `kyomind/weamind-infra` 的 `main` 上的 `manifests/deployment.yaml`。只有確認映像檔已是 `ghcr.io/kyomind/weamind:1.0.7`，才能把略過視為預期結果。替換規則找不到符合的字串時也可能沒有差異。

## 相關文件

- [發布與部署總覽](../release_and_deployment.md)說明各模組的分工。
- [持續整合與安全檢查](../software_quality_and_security_assurance/continuous_integration_and_security.md)說明 `.github/workflows/ci.yml` 的檢查內容。
- [容器化與執行環境部署](containerization_and_runtime_deployment.md)說明 `Dockerfile` 與 `docker-compose.prod.yml`。正式服務在 k3s 執行，Compose 的 `app` 預設未啟用。
- [建置與專案設定](../development_environment_and_workflow/build_and_project_configuration.md)整理 `Makefile` 指令與 `pyproject.toml` 設定。
