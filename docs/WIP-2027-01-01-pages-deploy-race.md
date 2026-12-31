# Pages 尚未部署新版 CodeWiki

整理日期：2027-01-01

## MEMOS

- `af9ea7f` 已把新版 `docs/wiki/` 推上 `main`，但同一個 commit 觸發的 Pages run `53015140098` 在 `deploy-pages` 步驟失敗（artifact 列表可見性延遲，上游 `actions/deploy-pages#451`）。線上 `/WeaMind/wiki/` 仍是 2026-11-06 舊版（`d5bb54d`）。
- 產物已驗證完整，不需要重跑 codewiki 或改檔：artifact `18350651443` 與 `af9ea7f` 的 `docs/wiki`、`docs/site` 逐檔相同。
- 下一步：觸發**一次新 run** 補部署——`gh workflow run pages.yml --ref main`。預期證據：run 成功；`/WeaMind/wiki/metadata.json` 的 `commit_id` 為 `3fa92a2a…`（wiki 生成於 `3fa92a2`，`af9ea7f` 未改程式）；`/wiki/weather_and_user_domain_services.md` 200、`/wiki/application_core.md` 404。
- 若新 run 仍失敗，先看 GitHub Actions 狀態頁，再考慮把 upload 與 deploy 拆成兩個 job 或在 deploy 前加短暫等待；上游還沒有用 artifact-id 部署的參數（`#399`）。

## 證據

- run `53015140098`：`upload-pages-artifact@v5` 在 `18:15:03.979Z` finalize artifact `18350651443`（737,003 bytes，digest `0d1a48b0…`）；`deploy-pages@v5` 於 `18:15:04.207Z` 查詢，`18:15:04.329Z` 回 `Found 0 artifact(s)`，gap 約 0.23 秒。前一成功的 run `52944135218`（`0894647`）同版本 action、gap 0.40 秒，`Found 1`。
- Pages deployment `8990766338`（`af9ea7f`）state failure `18:15:06Z`；最近成功 `8981999454`（`0894647`）`10:00:31Z`。
- 線上核對：`/WeaMind/wiki/metadata.json` 為 `2026-11-06T02:02:31Z`／`d5bb54d`／`gpt-6.1-terra`；`/wiki/application_core.md` 200、`/wiki/weather_and_user_domain_services.md` 404；`/WeaMind/` 與 artifact 的 `docs/site/index.html` SHA-256 相同（本次未改 `docs/site`）。
- artifact.tar 40 entries；`wiki/` 30 個檔案 = 24 個 Markdown（7 頂層 + 17 子頁）+ 6 個 json/png/html；與 `git ls-tree -r af9ea7f docs/wiki` 逐檔相同；`wiki/index.html` 的 `DOC_PATHS` 24 筆全部存在，`DOCS_BASE_PATH=''`（相對路徑，掛在 `/wiki/` 下正確）。
- 舊版 22 個 md 的路徑（`application_core.md`、`line_bot/*` 等）在新版不存在；部署後外部舊連結會 404，目前因為部署失敗仍有效。

## 已排除

- `gh run rerun 53015140098 --failed`：同一 job 重跑會再上傳一個同名 artifact，deploy 端變成 `Multiple artifacts named "github-pages" ... count 2` 而無法恢復（`#451`／`#338`）。
- 重跑 codewiki：產物已與 commit 一致，重跑只多花約 40 分鐘與模型呼叫。
