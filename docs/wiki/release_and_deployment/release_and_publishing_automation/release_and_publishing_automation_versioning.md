# 版本管理與 GitHub Release 自動化

WeaMind 在本機用 `scripts/changelog.sh` 整理提交紀錄、更新專案版本並建立 Git 標籤。當 GitHub 收到符合 `v*` 的標籤推送事件，`.github/workflows/auto-release.yml` 會建立 GitHub Release。維護者核可的繁中變更紀錄保存在 `CHANGELOG.md`，GitHub 則另外產生發布說明，兩份內容可能不同。

## 元件與資料流

`Makefile` 提供操作入口。以下以 `1.2.3` 示意同一個版本號如何從本機傳到兩條獨立的發布流程。

```mermaid
flowchart TD
    A["Git 標籤與提交歷史"] -->|整理提交摘要| B["scripts/changelog.sh prepare"]
    B -->|提供撰寫素材| C["維護者審閱 CHANGELOG.md 草稿"]
    C -->|明確核可| D["make changelog-release VERSION=1.2.3"]
    D --> E["更新 pyproject.toml 並執行 uv lock"]
    E --> F["分別提交變更紀錄與版本檔案"]
    F --> G["在版本提交建立附註標籤 v1.2.3"]
    G --> H["推送 main 與所有本機標籤"]
    H -->|分支推送| I["執行 main 的持續整合檢查"]
    H -->|標籤推送| J["auto-release.yml 建立 GitHub Release"]
    H -->|標籤推送| K["publish-release.yml 發布版本映像檔"]
```

`.github/workflows/publish-release.yml` 與 `Auto Release` 各自監聽標籤推送，彼此沒有等待關係。`.github/workflows/publish-ghcr.yml` 則依據 `main` 的 CI 執行結果決定是否發布 `latest`。整體事件關係見[版本發布與自動化發行](../release_and_publishing_automation.md)。

## 從提交歷史準備變更紀錄

在儲存庫根目錄執行下列指令。表中的 `x.y.z` 代表維護者選定的三段數字版本號。

| 指令 | 腳本入口 | 行為 |
| --- | --- | --- |
| `make changelog-status` | `status` | 顯示目錄、分支、基準標籤、目前版本與提交數。有新提交時列出摘要。 |
| `make changelog-prepare VERSION=x.y.z` | `prepare` | 檢查工作目錄與分支，列出提交主旨、短雜湊值與撰寫提示。省略 `VERSION` 只會省略目標版本提示。 |
| `make changelog-help` | `quick-help` | 顯示簡要流程。腳本另提供 `help`、`-h`、`--help` 與 `guide`。 |
| `make changelog-release VERSION=x.y.z` | `release` | 核可後才執行。會修改檔案、提交、建立標籤並推送到 `origin`。 |

`get_latest_tag()` 使用 `git describe --tags --abbrev=0`，從 `HEAD` 可到達的歷史尋找最近的標籤。它沒有依版本數字排序，也沒有篩選 `v*`。`show_status()` 用 `git rev-list` 計數，`collect_commits()` 用 `git log` 列出 `<基準標籤>..HEAD`，範圍排除基準標籤已涵蓋的提交。

若找不到標籤，腳本會代入 `v0.1.0`。若本機也缺少這個標籤，計數失敗會顯示為零，收集摘要時則可能出現警告。遇到預期外的零筆結果，先確認本機標籤與歷史是否完整。有效但沒有新提交的範圍仍可讓 `git log` 成功，因此看到撰寫提示也不能證明有新變更。

### 草稿與核可

1. 在 `main` 執行狀態檢查與準備指令。`check_git_status()` 用 `git diff-index --quiet HEAD --` 檢查已追蹤檔案，已暫存的修改也會阻擋準備作業。
2. 依 `.github/prompts/release.prompt.md` 將草稿寫入 `CHANGELOG.md`，保留未提交狀態。`prepare` 只印出素材。以 `## [x.y.z] - YYYY-MM-DD` 為標題，聚焦使用者可感受到的變化，略過例行依賴更新、格式調整與純重構。
3. 展示實際差異、採用的提交與重要的排除項目。若修改草稿，重新展示並等待明確核可。核可前不得更新版本檔、提交、建立標籤或推送。
4. 核可後再次比對草稿與核可內容。用 `git tag --list` 和 `git ls-remote --tags --refs origin` 核對標籤。腳本會推送所有本機標籤，若無法確認每個待推送標籤都已獲授權，先停止發布。

## 本機發布順序與檢查

`release_with_validation()` 先拒絕空白版本參數，再呼叫 `update_version()`。直接使用腳本的 `update` 也會進入同一個函式。兩個入口都會推送，腳本本身不會查驗草稿核可紀錄。

```mermaid
sequenceDiagram
    participant M as 維護者
    participant S as 發布腳本
    participant U as uv
    participant G as 本機 Git
    participant R as 遠端儲存庫
    M->>S: 核可後指定版本 1.2.3
    S->>G: 檢查 main 與相對 HEAD 的檔案差異
    G-->>S: 僅有 CHANGELOG.md 變更
    S->>S: 寫入並回讀 pyproject.toml 的版本
    S->>U: 執行 uv lock
    U-->>S: 更新 uv.lock 成功
    S->>G: 單獨提交 CHANGELOG.md
    S->>G: 暫存 pyproject.toml 與 uv.lock
    alt 暫存區有版本變更
        S->>G: 提交版本檔並建立附註標籤 v1.2.3
        S->>R: 執行 git push origin main --tags
        R-->>S: 回報推送結果
    else 暫存區沒有變更
        S-->>M: 中止發布，保留已完成的提交
    end
```

- **版本格式**採用 `^[0-9]+\.[0-9]+\.[0-9]+$`。輸入 `1.2.3`，腳本會替標籤加上 `v`。帶有 `v` 前綴、預發布後綴或建置資訊的輸入都會被拒絕。腳本不檢查版本是否遞增，也沒有在寫檔前檢查標籤是否已存在。
- **工作目錄**由 `check_git_status_for_release()` 以 `git diff --name-only HEAD` 檢查。只允許根目錄的 `CHANGELOG.md` 有差異。準備與發布的差異檢查都不涵蓋未追蹤檔案，可另用 `git status --short` 確認。
- **版本檔案**依賴 `pyproject.toml` 中以 `version = ` 開頭的行。腳本使用 BSD 風格的 `sed -i ''` 取代後，再用 `grep` 與 `cut` 回讀比對。若調整欄位格式或改用 GNU sed，需重新檢查這一步。`Makefile` 明確用 `zsh` 執行腳本，直接執行檔案則依首行使用 `/bin/bash`。
- **標籤位置**在版本提交上。正常流程中，前一筆提交保存核可的變更紀錄，標籤所指的提交包含更新後的專案版本與鎖定檔。

## GitHub Release 的建立與驗證

`.github/workflows/auto-release.yml` 的 `release` 工作在 `ubuntu-latest` 上執行。觸發條件只有符合 `v*` 的標籤推送，沒有重做本機的三段數字、分支或核可檢查。單獨推送 `main` 不會觸發這項工作。

1. `actions/checkout@v7` 設定 `fetch-depth: 0`，取得完整 Git 歷史供版本比較。
2. `softprops/action-gh-release` 固定在提交 `b8fc24e13ab96efed5a0dd7ec0e96411a26065e3`。工作流程授予 `contents: write`，並將 `secrets.GITHUB_TOKEN` 傳入 `GITHUB_TOKEN`。
3. `generate_release_notes: true` 要求 GitHub 自動產生說明。工作流程沒有指定 `CHANGELOG.md` 作為發布正文。

本機成功訊息只確認推送指令成功。以 `v1.2.3` 為例，可用 `gh run list --workflow auto-release.yml` 查找執行紀錄，並用 `gh release view v1.2.3` 核對標籤與發布說明。完整驗收還包括以下兩項。

- 依[持續整合與安全性檢查](../../software_quality_and_security_assurance/continuous_integration_and_security.md)確認 `main` 的 CI 與 CodeQL 成功。
- 依[映像檔發布與部署版本更新](release_and_publishing_automation_images.md)確認多平台版本映像檔已發布，且 `weamind-infra` 的版本更新 PR 已建立或更新。若因沒有差異而略過 PR，需核對該儲存庫 `main` 上的 `manifests/deployment.yaml` 已使用目標映像檔。

## 中斷時如何判斷進度

腳本使用 `set -e`，失敗時不會自動還原已完成的檔案修改、提交或標籤。先找出最後成功的步驟，再決定如何處理。

| 現象 | 核對方式 |
| --- | --- |
| 工作目錄乾淨，卻回報有其他變更 | 當差異清單為空，`echo "$changed_files"` 仍輸出一個空白行，經 `grep -v` 與 `wc -l` 可能計為一筆。這會在「是否繼續」提示前中止。先核對核可草稿是否仍有差異。 |
| 版本回讀或 `uv lock` 失敗 | 用 `git diff HEAD -- pyproject.toml uv.lock` 檢查已寫入的內容。此時腳本尚未提交變更紀錄。 |
| 沒有版本變更可提交，或標籤已存在 | 用 `git log -2 --oneline` 確認已完成哪些提交，再用 `git show v1.2.3` 核對既有標籤指向。建立標籤失敗時，版本提交可能已完成。 |
| 推送失敗 | 本機提交與標籤仍會保留。推送未指定 `--atomic`，應分別核對遠端 `main` 和標籤，再決定是否補推，避免重跑整段發布流程。 |
| 有 GitHub Release 卻找不到版本映像檔 | 分別檢查 `auto-release.yml` 與 `publish-release.yml` 對應同一標籤的執行結果。 |
