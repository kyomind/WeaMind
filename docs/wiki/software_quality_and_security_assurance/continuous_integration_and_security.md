# 持續整合與安全檢查

WeaMind 在變更送往 `main` 時，分別驗證 Python 程式、套件相依性與 Docker 映像建置。CodeQL 另行分析 Python 和 GitHub Actions 工作流程。每週維護則由 Dependabot 提出版本更新，並由獨立腳本檢查先前忽略的漏洞公告是否已有修補版本或已撤回。

## 觸發事件與工作分工

`.github/workflows/ci.yml` 的兩個工作沒有設定 `needs`，可以並行執行。兩者都成功才會讓整體 `CI` 成功。CodeQL 與例外檢查各自回報結果，排查失敗時應先確認工作流程名稱。

```mermaid
flowchart TD
    Change["推送至 main 或提出以 main 為目標的合併請求"] --> CI["執行 CI"]
    Change --> Q["執行 CodeQL"]
    Sun["每週日定期掃描"] --> Q
    Q --> Alerts["按語言回報程式碼掃描結果"]
    CI --> Quality["檢查程式碼、相依套件與測試"]
    CI --> Build["驗證 Docker 映像建置"]
    Quality --> Result["彙整 CI 結果"]
    Build --> Result
    Result --> Gate{"推送至 main 且 CI 成功？"}
    Gate -->|是| Verify["發布流程比對 main 與通過檢查的提交"]
    Gate -->|否| Stop["略過 latest 發布"]
    Verify -->|相同| Publish["重新建置並推送 latest"]
    Verify -->|不同| Stop
```

| 設定檔 | 觸發時機 | 執行內容 |
| --- | --- | --- |
| `.github/workflows/ci.yml` | 推送至 `main`、以 `main` 為目標的 `pull_request` | 執行 `code-quality-check` 與 `docker-build-validate` |
| `.github/workflows/codeql.yml` | 同上，另於每週日臺灣時間 08:00（UTC 00:00）排程執行 | 以 `analyze` 矩陣分別分析 `actions` 與 `python` |
| `.github/workflows/check-pip-audit-ignores.yml` | 每週一臺灣時間 11:00（UTC 03:00）或手動觸發 `workflow_dispatch` | 執行 `check-pip-audit-ignores`，列出需要重新評估的例外 |
| `.github/dependabot.yml` | 兩種套件生態系統各自每週檢查 | 提出 Python 套件與 GitHub Actions 的版本更新請求 |

## 程式碼品質與測試

`code-quality-check` 在 `ubuntu-latest` 上使用 `ghcr.io/astral-sh/uv:python3.12-bookworm-slim` 容器。取出程式碼後，先以 `uv sync --locked` 按 `uv.lock` 安裝相依套件，包含 `pyproject.toml` 的 `dev` 群組。接著安裝 `git`、`curl`、`gnupg`、`libatomic1` 和 `nodejs`，讓 Pyright 直接使用已安裝的 Node.js。

下列步驟依序執行。若其中一步失敗，後續步驟通常會跳過，因此缺少測試報告時應先查看第一個失敗的步驟。

| 順序 | 指令 | 檢查範圍與產出 |
| --- | --- | --- |
| 1 | `uv run ruff check .` | 套用專案的程式碼規則，包含安全相關的 `S` 系列及測試檔專屬例外 |
| 2 | `uv run ruff format --check .` | 檢查格式，保留原檔內容 |
| 3 | `uv run pyright` | 依 `typeCheckingMode = "basic"` 檢查型別 |
| 4 | `uv run bandit -c bandit.yaml -r app` | 遞迴檢查 `app` 內的 Python 程式碼 |
| 5 | `uv run pip-audit --progress-spinner=off` | 比對目前環境中已安裝套件的已知漏洞，涵蓋開發相依套件 |
| 6 | `uv run pytest --cov=app --cov-report=xml --cov-report=term-missing` | 執行測試，輸出 `coverage.xml` 並在終端機列出未涵蓋的程式行 |

`pyproject.toml` 指定從 `tests` 收集 `test_*.py`，每個測試的逾時為 30 秒，警告視為錯誤。覆蓋率統計包含 `app` 的分支，排除 `tests/*` 與 `.venv/*`。這個測試指令沒有設定最低覆蓋率門檻。

### 覆蓋率上傳與失敗判讀

測試成功後，`codecov/codecov-action` 使用 `secrets.CODECOV_TOKEN` 上傳報告。只有事件為 `pull_request` 且 `github.actor` 為 `dependabot[bot]` 時，才會略過上傳，以避免讀取該情境下無法取得的密鑰。測試和覆蓋率計算仍會執行。

上傳步驟設定了 `fail_ci_if_error: true`。若測試已通過，但工作停在上傳步驟，應先確認本次執行是否產生 `coverage.xml`，再檢查 Codecov 回報的授權或傳輸錯誤。

## 容器建置與發布界線

`docker-build-validate` 在另一台 `ubuntu-latest` 執行器上設定 Docker Buildx，以儲存庫根目錄為建置內容，使用 `Dockerfile` 建置 `weamind-ci-test:${{ github.sha }}`。參數 `--progress=plain` 保留逐步建置紀錄，`--load` 將映像載入該執行器的 Docker。這個工作沒有啟動服務、執行健康檢查或推送映像。

`Dockerfile` 先複製 `pyproject.toml` 和 `uv.lock`，執行 `uv sync --locked --no-dev`，再複製專案到 `/code`。因此，品質檢查環境可能含有映像未安裝的開發工具。若只有建置失敗，可從紀錄分辨問題出在安裝執行期相依套件，或複製專案檔案的階段。

`.github/workflows/publish-ghcr.yml` 監聽 `CI` 的 `workflow_run`。只有推送至 `main` 且成功的執行才會進入發布工作。該工作取出 `main`，比對 `HEAD` 與 `workflow_run.head_sha`。若分支已前進，會設定 `should_publish=false` 並正常結束。相符時才會重新建置並推送 `latest`。詳見[發布與發行自動化](../release_and_deployment/release_and_publishing_automation.md)及[容器化與執行環境部署](../release_and_deployment/containerization_and_runtime_deployment.md)。

## 安全掃描範圍與權限

| 工具 | 輸入與設定 | 如何解讀結果 |
| --- | --- | --- |
| Bandit | `bandit.yaml` 的 `tests` 明列規則，掃描起點為 `app` | 依規則編號與檔案位置檢查硬編碼密碼、危險反序列化、子行程呼叫或 SQL 組合等問題 |
| pip-audit | `ci.yml` 中同步完成的 Python 環境 | 依套件名稱、已安裝版本和漏洞公告判斷應更新的相依套件。CI 指令目前沒有指定忽略項目 |
| CodeQL | `.github/workflows/codeql.yml` 指定 `security-extended,security-and-quality`，並載入 `.github/codeql/codeql-config.yml` | 依 `/language:actions` 或 `/language:python` 查看結果。設定排除 `migrations/**` 與 `**/migrations/**`，矩陣未列入前端 JavaScript |

`bandit.yaml` 列出 `*.py`，排除 `migrations`、`tests`、`.venv`、`__pycache__` 和 `coverage_html_report`。`skips` 下的 `B101` 和 `B603` 只是註解，`B603` 仍列在 `tests`。設定檔也列出 `HIGH` 和 `MEDIUM` 信心與嚴重程度，但 CI 指令未明確傳入這兩項篩選門檻。

CodeQL 的兩個矩陣工作都使用 `ubuntu-latest` 和 `build-mode: none`。各自執行 `github/codeql-action/init@v4` 與 `github/codeql-action/analyze@v4`。`fail-fast: false` 讓其中一項失敗時，另一項仍能完成分析。

- `CI` 與例外檢查只宣告 `contents: read`。CI 內的 Codecov 和 Docker Buildx 動作固定到完整提交 SHA，取出程式碼則使用 `actions/checkout@v7`。
- CodeQL 的 `analyze` 另有 `actions: read`、`packages: read` 和 `security-events: write`，可讀取分析所需資源並寫入安全掃描結果。

## 追蹤 pip-audit 例外

`scripts/check_pip_audit_ignores.py` 回答的是「先前忽略的公告現在能否處理？」。它從目前工作目錄遞迴搜尋，因此在本機重現時應從儲存庫根目錄執行。工作流程以 `python3 scripts/check_pip_audit_ignores.py` 啟動，並把 `github.token` 傳入 `GITHUB_TOKEN`。

```mermaid
flowchart TD
    Files["逐行讀取儲存庫中的 UTF-8 文字檔"] --> Hits{"找到符合格式的 GHSA 例外？"}
    Hits -->|否| Empty["結束碼 0，無須查詢公告"]
    Hits -->|是| Index["保留每個命中位置，公告編號去重並排序"]
    Index --> Fetch["逐一查詢 GitHub Advisory API"]
    Fetch -->|查詢失敗| Error["拋出例外，檢查未完成"]
    Fetch -->|全部成功| Parse["彙整撤回時間與首個修補版本"]
    Parse --> Action{"任一公告已撤回或有修補版本？"}
    Action -->|否| Keep["結束碼 0，列出仍待追蹤的公告"]
    Action -->|是| Review["結束碼 1，列出需要複查的公告與位置"]
```

### 從檔案位置追溯公告

1. `find_ignore_hits()` 略過 `SKIP_DIRS` 中的路徑片段及無法以 UTF-8 解碼的檔案。每次命中都建立一筆不可變的 `IgnoreHit`，記錄 `advisory_id`、相對路徑 `path` 和從 1 起算的 `line_number`。
2. `IGNORE_PATTERN` 只辨識以等號連接的 `--ignore-vuln=` 和 `GHSA-` 後接三組以連字號分隔的小寫英數字。空格分隔的參數及 CVE 編號不會命中。搜尋涵蓋文件與註解，因此應先確認命中位置是否真的會執行。
3. `main()` 對每個不同的編號只查詢一次。`fetch_advisory()` 請求 `https://api.github.com/advisories/{advisory_id}`，逾時設定為 30 秒。有 `GITHUB_TOKEN` 時才附加授權標頭。HTTP 或網路錯誤會轉成 `RuntimeError`，中止本次檢查。
4. `parse_advisory()` 收集各筆 `vulnerabilities` 中非空的 `first_patched_version`，去重、排序後存入 `AdvisoryStatus.patched_versions`，並保留編號、摘要、公告網址和 `withdrawn_at`。
5. `print_report()` 列出命中位置。只要有一筆 `AdvisoryStatus.is_actionable` 為真，即撤回時間不是 `None` 或修補版本集合非空，就回傳 `1`。若沒有命中或全部仍待修補，則回傳 `0`。

**收到複查通知時，先核對公告中的套件與版本範圍。** 腳本彙整整份公告，沒有比對 `uv.lock` 或本機已安裝版本。若公告已撤回，可先移除例外再掃描。若已有適用的修補版本，先更新相依套件與鎖定檔，再移除例外並重跑 pip-audit。若紀錄顯示 `Failed to fetch`，應先排除查詢錯誤，再手動重跑工作流程。

## 依賴更新與本機重現

`.github/dependabot.yml` 對根目錄 `/` 的 `pip` 與 `github-actions` 分別設定每週檢查、最多 5 個未結案的版本更新請求，以及 `rebase-strategy: auto`。提交訊息都包含異動範圍，前綴分別為 `chore(deps)` 和 `chore(actions)`。更新請求若以 `main` 為目標，會走前述 CI 與 CodeQL 流程。

在儲存庫根目錄執行 `uv sync --locked` 後，可依失敗步驟選用下列指令。

| 目的 | 本機指令 | 預期輸出 |
| --- | --- | --- |
| 重現 CI 覆蓋率測試 | `make test-cov` | 終端機摘要與 `coverage.xml` |
| 保存 Bandit 結果 | `make security-bandit` | `security-reports/bandit-report.json` |
| 保存相依套件掃描結果 | `make security-audit` | `security-reports/pip-audit-report.json` |
| 確認例外是否仍需保留 | `uv run python scripts/check_pip_audit_ignores.py` | 命中位置與公告狀態，或沒有命中的訊息 |

`Makefile` 中的 `make test` 只執行 `uv run pytest`，`make check` 用於預覽本機分支清理。其他開發指令見[建置與專案設定](../development_environment_and_workflow/build_and_project_configuration.md)。效能量測與事件狀態探查另見[效能測試與診斷](performance_testing_and_diagnostics.md)。
