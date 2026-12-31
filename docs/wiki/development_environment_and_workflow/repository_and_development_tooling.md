# 版本庫與開發工具

WeaMind 的八支 zsh 腳本協助開發者同時處理多個分支、辨識失去遠端對應的本機分支，以及匯出或清理工作目錄中的文件。它們由版本庫根目錄的 `Makefile` 呼叫，操作本機 Git 與檔案系統，不需啟動 FastAPI、資料庫或容器。

## 指令與影響範圍

請在要操作的工作樹根目錄執行。**`make prune` 會直接強制刪除本機分支**，只想清理過期工作樹紀錄時請用 `make worktree-clean`。專案的其他建置、測試及設定指令見[建置與專案設定](build_and_project_configuration.md)。

| 指令 | `Makefile` 以 `zsh` 執行的腳本 | 操作與確認方式 |
| --- | --- | --- |
| `make worktree-list` | `scripts/worktree_list.sh` | 以 `git worktree list` 列出工作樹、提交與分支。 |
| `make worktree-add` | `scripts/worktree_add.sh` | 輸入分支名稱，建立工作樹，必要時一併建立本機分支。 |
| `make worktree-remove` | `scripts/worktree_remove.sh` | 選擇編號後移除工作樹，保留分支。按 Enter 即同意。 |
| `make worktree-clean` | `scripts/worktree_clean.sh` | 執行 `git worktree prune`，清除符合 Git 過期條件的管理紀錄。 |
| `make check` | `scripts/cleanup_local_branches_preview.sh` | 更新遠端追蹤資訊並列出候選分支，保留本機分支。 |
| `make prune` | `scripts/cleanup_local_branches.sh` | 重新更新並計算候選分支，逐一執行 `git branch -D`，不再詢問。 |
| `make export-docs` | `scripts/export_branch_docs.sh` | 將 `docs/` 與 `prd/` 的內容複製到固定的 OneDrive 路徑。 |
| `make clean-docs` | `scripts/clean_docs.sh` | 列出 `docs/` 頂層待刪項目，按 `y` 或 `Y` 才執行刪除。 |

## 元件與資料流

每個目標各自啟動一支腳本。工作樹共用本機分支，但各有自己的檔案與 `HEAD`。因此，執行位置會決定分支清理時跳過哪個分支，也會決定匯出時讀到哪份文件。

```mermaid
flowchart LR
    M["Makefile"] --> W["工作樹管理腳本"]
    M --> B["本機分支預覽與清理腳本"]
    M --> E["文件匯出腳本"]
    M --> C["文件清理腳本"]
    W -->|"列出、新增、移除或清理"| G["Git 工作樹與管理紀錄"]
    W -->|"查詢或建立"| L["本機分支"]
    R["遠端版本庫"] -->|"更新遠端追蹤參照"| T["本機的遠端追蹤參照"]
    T -->|"比對 origin 下的同名參照"| B
    L -->|"列舉分支"| B
    B -->|"僅清理腳本嘗試刪除"| L
    H["目前的分支名稱"] -->|"組合日期與路徑"| E
    D["目前工作樹的 docs/"] -->|"遞迴複製內容"| E
    P["目前工作樹的 prd/"] -->|"接著複製內容"| E
    E --> O["OneDrive 分支文件目錄"]
    C -->|"確認後刪除頂層檔案"| D
```

## 建立與移除工作樹

例如，要從目前提交開始開發 `feature/location-settings`，先用 `git status -sb` 確認所在分支，再用 `make worktree-list` 查詢既有工作樹。執行 `make worktree-add` 時，畫面最多顯示十筆符合 `feature/`、`hotfix/` 或 `bugfix/` 的本機或遠端分支。這份清單只供參考，請輸入完整的本機分支名稱。

```mermaid
flowchart TD
    A["讀取分支名稱"] --> B{"名稱為空、等於 main 或目標目錄已存在？"}
    B -->|"是"| X["停止並顯示原因"]
    B -->|"否"| C{"本機 refs/heads/ 下有此分支？"}
    C -->|"有"| D{"目前工作樹已使用此分支？"}
    D -->|"是"| X
    D -->|"否"| E["以 git worktree add 檢出既有分支"]
    C -->|"沒有"| F["以 git worktree add -b 從目前 HEAD 建立分支"]
    E --> G{"Git 建立成功？"}
    F --> G
    G -->|"否"| X
    G -->|"是"| H["顯示新工作樹的路徑與切換指令"]
```

- **起點**取決於本機分支。若只有 `origin/feature/location-settings`，腳本仍會從目前的 `HEAD` 建立新分支。要接續遠端進度，請先建立對應的本機追蹤分支。
- **路徑**採用 `../WeaMind-$TARGET_BRANCH`，保留斜線。上述範例會建立 `../WeaMind-feature/location-settings`。腳本會印出 `cd` 指令，原終端機仍停在原目錄。
- **分支占用**由 Git 最後檢查。若另一棵工作樹已檢出該分支，可用 `make worktree-list` 找到它，直接到該目錄繼續開發。

### 結束工作時

1. 在待移除的工作樹執行 `git status --short`，確認已保存需要的修改與未追蹤檔案。若要匯出該分支的文件，先在這裡完成匯出並核對內容。
2. 回到主要工作樹根目錄，執行 `make worktree-remove`。腳本從 `git worktree list --porcelain` 取得路徑，只排除與 `pwd` 相等的項目。若從其他工作樹執行，主要工作樹也可能出現在選單。路徑含空白時，腳本可能把它拆成多個選項。
3. 輸入清單內的編號，核對完整路徑。**只有單獨輸入 `n` 或 `N` 才會取消**，其他回答都會呼叫 `git worktree remove`。腳本未加 `--force`，Git 若拒絕移除，請先檢查變更與工作樹狀態。
4. 用 `make worktree-list` 確認結果。若曾在 Git 之外刪除目錄，才需要考慮用 `make worktree-clean` 清除過期紀錄。這個指令不會刪除本機分支。

## 判讀分支清理預覽

`make check` 和 `make prune` 各自執行同一套篩選。兩者都會先執行 `git fetch --prune`，因此預覽也會改變本機的遠端追蹤參照。兩次執行之間若分支狀態改變，實際刪除名單也會改變。

```mermaid
sequenceDiagram
    participant U as 開發者
    participant S as 預覽或清理腳本
    participant G as 本機 Git
    U->>S: 執行 make check 或 make prune
    S->>G: 執行 git fetch --prune
    S->>G: 讀取目前分支並列出本機分支
    loop 逐一檢查目前分支以外的分支
        S->>G: 查驗 refs/remotes/origin/ 下的同名參照
        alt 找到同名參照
            S->>S: 保留分支
        else 查驗失敗且正在預覽
            S-->>U: 顯示候選分支
        else 查驗失敗且正在清理
            S->>G: 以 git branch -D 嘗試刪除分支
            G-->>U: 顯示刪除結果或錯誤
        end
    end
```

判斷依據只有 `refs/remotes/origin/$branch` 是否存在。腳本不檢查合併狀態、實際追蹤的上游或其他遠端，也沒有特別保護 `main`。例如，剛建立且尚未推送的功能分支，從主要工作樹執行預覽時就可能列入名單。Git 會拒絕刪除其他工作樹正使用的分支，移除該工作樹後，這層保護也會消失。

執行清理前，先確認擷取成功，再用 `git branch -vv` 核對上游，並以 `git log --oneline main..feature/location-settings` 檢視範例分支上尚未包含在 `main` 的提交。若有任何分支要保留，請停止批次清理。兩支腳本都未設定 `set -e`，擷取失敗時仍可能使用舊參照，個別刪除失敗也可能繼續處理下一筆。最後用 `git branch --list` 確認實際結果。

## 匯出與清理文件

### 匯出目前工作樹的文件

`make export-docs` 直接複製磁碟上的內容，可能包含未提交、未追蹤或由 Git 忽略的內部文件。執行前請檢查 `prd/` 的內容與同步目的地。腳本將基底目錄寫死為以下路徑，並要求它和來源 `docs/` 都已存在。

```text
/Users/kyo/Library/CloudStorage/OneDrive-個人/WeaMind/branch-docs
```

腳本用 `date +%Y-%m-%d` 取得本機日期，從分支名稱開頭移除一次 `feature/`，再以連字號組合兩者。假設日期為 `2027-01-01`，實際相對路徑如下。

| 分支 | 基底目錄下的匯出路徑 |
| --- | --- |
| `feature/location-settings` | `2027-01-01-location-settings/` |
| `hotfix/webhook` | `2027-01-01-hotfix/webhook/` |

腳本拒絕使用已存在的目標目錄。建立目錄後，它先複製 `docs/*`，再複製 `prd/*`，保留子目錄結構，但省略來源父目錄。兩邊的同名目錄可能合併，同名檔案可能被後複製的版本覆寫。預設 zsh 的 `*` 會略過來源頂層的隱藏項目。

**匯出失敗時先檢查目標目錄。** 腳本使用 `set -e`，卻未預先檢查 `prd/`。若缺少該目錄，或任一來源沒有符合 `*` 的項目，預設 zsh 可能中止執行，留下空目錄或部分副本。先核對並保存已有內容，再處理同名目錄衝突。成功訊息與 `ls -la` 只能確認本機複製流程已結束，無法確認雲端同步狀態。

### 清理文件前核對保留名單

`make clean-docs` 獨立執行，不會檢查是否已經匯出。它進入 `docs/` 後以 `*` 列舉頂層項目，跳過目錄，並依檔名保留 `Architecture.md`、`Example.md`、`Todo.md`。確認後只對通過 `-f` 檢查的候選項目執行 `rm`。

| 路徑範例 | 預設行為 |
| --- | --- |
| `docs/Architecture.md` | 名稱在保留清單內。 |
| `docs/Architecture-Code.md` | 即使已納入 Git 追蹤，仍會列入刪除清單。 |
| `docs/wiki/`、`docs/adr/` | 跳過整個目錄，不處理其中的檔案。 |
| `docs/.notes`、`prd/` | 前者不符合預設的 `*`，後者在清理範圍之外。 |

先用 `git status --short -- docs/` 檢查本機變更，再逐項核對腳本印出的清單。若看到仍需保留的檔案，按 `n` 取消。腳本不會替未提交內容建立備份，也不會在中途失敗時復原已刪除的檔案。
