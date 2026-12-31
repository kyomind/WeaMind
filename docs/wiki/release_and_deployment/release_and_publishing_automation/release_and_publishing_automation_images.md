# 容器映像檔發布與部署版本更新

WeaMind 透過兩條 GitHub Actions 工作流程將映像檔推送到 GitHub Container Registry（GHCR）。通過 CI 的 `main` 提交可更新 `latest`。推送 `v*` Git 標籤則會發布版本映像檔，並向 `kyomind/weamind-infra` 提出部署變更。**映像檔發布、部署 PR 建立與實際上線是三個不同的狀態**。本模組負責前兩項。

## 發布架構與事件來源

```mermaid
flowchart TD
    M["推送至 main"] --> C["CI 完成"]
    C --> A["publish-ghcr.yml 檢查事件、結果與提交"]
    A -->|符合條件| L["建置並推送 latest"]
    T["推送 Git 標籤 v1.0.7"] --> V["publish-release.yml 解析版本"]
    T --> R["auto-release.yml 建立 GitHub Release"]
    V --> B["建置並推送 1.0.7、1.0、1"]
    D["儲存庫根目錄與 Dockerfile"] --> L
    D --> B
    L --> G["GHCR 的 weamind 映像檔"]
    B --> G
    B -->|推送成功後傳入 1.0.7| S["open_infra_version_pr.sh"]
    S -->|部署清單有變更| P["在 weamind-infra 建立或更新 PR"]
```

兩條流程各自執行 `build-and-push`。版本流程會從 Git 標籤指向的原始碼重新建置，不會把現有的 `latest` 改掛版本標籤。

| 工作流程 | 啟動條件 | 發布結果 |
| --- | --- | --- |
| `.github/workflows/publish-ghcr.yml` | 收到 `main` 的 `CI` 完成事件，再檢查結果、事件來源與提交 | 只更新 `latest`，不修改部署清單 |
| `.github/workflows/publish-release.yml` | 推送符合 `v*` 的 Git 標籤，未設定等待 CI 的條件 | 推送三層版本標籤，僅將完整版本交給部署腳本 |

`.github/workflows/auto-release.yml` 也監聽 `v*`，與版本映像檔流程各自啟動。部署 PR 中的發行頁連結由腳本依版本組成，因此即使 PR 已建立，對應的 GitHub Release 仍可能尚未完成。標籤來源與發行說明見[版本管理與發行](release_and_publishing_automation_versioning.md)。

## 何時更新 latest

`.github/workflows/ci.yml` 的工作流程名稱 `CI` 必須與 `workflow_run.workflows` 中的名稱一致。CI 的 `docker-build-validate` 使用 `--load` 在執行環境內驗證建置。發布流程只取用 CI 的結果與提交資訊，會自行建置要推送的映像檔。各項檢查見[持續整合與安全檢查](../../software_quality_and_security_assurance/continuous_integration_and_security.md)。

```mermaid
flowchart TD
    A["收到 main 的 CI 完成事件"] --> B{"結果為 success、事件為 push 且 head_branch 為 main？"}
    B -->|否| C["略過整個 build-and-push 作業"]
    B -->|是| D["取出 main 並執行 git rev-parse HEAD"]
    D --> E{"取出的 SHA 與 workflow_run.head_sha 相同？"}
    E -->|否| F["記錄兩個 SHA，輸出 should_publish=false 並正常結束檢查"]
    E -->|是| G["輸出 should_publish=true"]
    G --> H["設定 Buildx、登入 GHCR 並推送 latest"]
```

例如，提交 A 通過 CI 後，若發布作業取出的 `main` 已指向提交 B，`Verify published commit` 會以 `exit 0` 結束，後續三個步驟全部略過。這樣可以避免用 A 的檢查結果發布 B。比對只發生在取出程式碼後，建置期間若分支再次前進，推送前沒有第二次比對。

## 共用建置環境與權限

兩條流程都在 `ubuntu-latest` 上使用 `actions/checkout@v7`、`docker/setup-buildx-action`、`docker/login-action` 和 `docker/build-push-action`。版本流程另設 `fetch-depth: 0` 以取得完整歷史。

| 項目 | 設定與用途 |
| --- | --- |
| 建置輸入 | `context: .` 與 `file: ./Dockerfile`。根目錄的 `Dockerfile` 先複製 `pyproject.toml` 和 `uv.lock`，執行 `uv sync --locked --no-dev`，再將專案複製到 `/code`。 |
| 平台與輸出 | `platforms: linux/amd64,linux/arm64` 搭配 `push: true`，將兩種架構的建置結果推送到 `ghcr.io/${{ github.repository_owner }}/weamind`。 |
| 建置快取 | `cache-from: type=gha` 讀取 GitHub Actions 快取，`cache-to: type=gha,mode=max` 回存建置層。 |
| 原始碼與套件 | `contents: read` 用於讀取儲存庫，`packages: write` 用於發布套件。登入 `ghcr.io` 時使用 `github.actor` 與 `secrets.GITHUB_TOKEN`。 |
| 跨儲存庫操作 | 僅 `Open infra version PR` 步驟將 `secrets.WEAMIND_INFRA_PR_TOKEN` 傳入 `GH_TOKEN`，供 `gh` 與 Git 存取目標儲存庫、推送分支及管理 PR。 |

容器啟動方式與各環境的設定見[容器化與執行環境部署](../containerization_and_runtime_deployment.md)。

## 從 Git 標籤產生映像檔標籤

以 `GITHUB_REF=refs/tags/v1.0.7` 為例，`Extract version from tag` 使用 `VERSION=${GITHUB_REF#refs/tags/v}` 移除前綴，再依句點切分。步驟將結果寫入 `$GITHUB_OUTPUT`，供建置與部署步驟讀取。

| 步驟輸出 | 取值方式 | GHCR 上的完整名稱 |
| --- | --- | --- |
| `steps.version.outputs.full` | 保留完整版本 | `ghcr.io/kyomind/weamind:1.0.7` |
| `steps.version.outputs.minor` | `cut -d. -f1-2` 取前兩段 | `ghcr.io/kyomind/weamind:1.0` |
| `steps.version.outputs.major` | `cut -d. -f1` 取第一段 | `ghcr.io/kyomind/weamind:1` |

`v*` 只篩選標籤名稱，沒有驗證語意化版本或比較版本先後。例如，推送 `v1.0.8-rc.1` 也會寫入 `1.0` 和 `1`，並將 `1.0.8-rc.1` 傳給部署腳本。補發舊版本時，同一組短標籤也可能重新指向舊版。部署清單使用完整版本，後續單獨更新短標籤不會改變清單中的版本字串。

## 跨儲存庫部署 PR

版本映像檔推送成功後，工作流程以 `bash ./scripts/open_infra_version_pr.sh "1.0.7"` 呼叫腳本。`scripts/open_infra_version_pr.sh` 固定使用 `ghcr.io/kyomind/weamind`，而工作流程依 `github.repository_owner` 組成映像檔名稱。若移轉儲存庫，須一併核對這兩個位置、目標儲存庫及發行頁網址。

```mermaid
sequenceDiagram
    participant W as 版本發布作業
    participant S as 部署更新腳本
    participant L as 暫存工作目錄
    participant I as 基礎設施儲存庫
    W->>S: 傳入完整版本 1.0.7 與 GH_TOKEN
    S->>S: 檢查參數、憑證與工具
    S->>I: 複製 main 到暫存目錄
    S->>L: 建立或重設 bump-weamind-1.0.7
    S->>L: 讀取原映像檔並替換 manifests/deployment.yaml 中的版本
    alt 清單沒有差異
        S-->>W: 正常結束，略過推送與 PR
    else 清單有差異
        S->>L: 以 github-actions[bot] 提交清單
        S->>I: 使用 git push --force-with-lease 推送版本分支
        S->>I: 依來源分支查詢開啟中的 PR
        alt 已有 PR
            S->>I: 更新第一筆符合的 PR 標題與內文
        else 尚無 PR
            S->>I: 建立以 main 為目標的 PR
        end
    end
    S->>L: 結束時清除暫存目錄
```

腳本使用 `gh auth setup-git` 設定 Git 認證，並以 `git switch -C` 從目標儲存庫的 `main` 準備版本分支。重跑同一版本會沿用分支名稱，重新產生變更。腳本只提交 `manifests/deployment.yaml`，不會合併 PR 或操作 Kubernetes 叢集。

PR 內文包含原映像檔、目標映像檔與 `https://github.com/kyomind/WeaMind/releases/tag/v1.0.7`。原值取自第一個 `image:` 欄位，實際替換則由 `sed` 比對映像檔路徑。若清單包含多個容器，應以清單差異確認變更對象，因為第一個欄位可能屬於其他容器。

## 如何判讀發布結果

| 現象 | 優先檢查 |
| --- | --- |
| 工作流程成功，`latest` 卻未更新 | 查看 `Verify published commit` 的 `checked_out_sha` 與 `workflow_run_head_sha`，並確認 `Build and push` 是否實際執行。 |
| 已有版本映像檔，`Open infra version PR` 卻失敗 | 先確認 `GH_TOKEN` 是否來自 `WEAMIND_INFRA_PR_TOKEN`，再檢查複製、推送與 PR 操作的紀錄。腳本會檢查 `gh`、`git`、`sed`、`grep`、`mktemp`，讀取原值時還會用到 `head` 與 `awk`。此步驟失敗不會撤回已推送的映像檔。 |
| 出現 `No manifest change detected. Skipping PR creation.` | `git diff --quiet` 未偵測到差異。核對目標 `main` 的清單，確認是已採用該版本，還是映像檔格式未被替換規則匹配。 |
| 推送分支後沒有新 PR | 依 `bump-weamind-1.0.7` 查詢既有 PR，確認是否已由 `gh pr edit` 更新。若分支存在但查無 PR，檢查 `gh pr list` 與 `gh pr create` 的執行結果。 |

如需對照其他發布事件與產物，請見[版本發布與自動化發行](../release_and_publishing_automation.md)。
