# 新版 CodeWiki 已上 Pages

整理日期：2027-01-01

## MEMOS

- `af9ea7f` 的首次 Pages 部署（run `53015140098`）因 artifact 列表可見性延遲失敗；同日改用 `workflow_dispatch` 開新 run `53050291432` 成功（deployment `8994948227`，`22:43:29Z`）。線上 `/WeaMind/wiki/` 已是新聚類版（metadata `3fa92a2`、`gpt-6.3-astra`）。
- 關鍵教訓：這種 `No artifacts named "github-pages"` 失敗**不要 rerun 同一個 run**——會再上傳一個同名 artifact，deploy 端變成 `Multiple artifacts named "github-pages" ... count 2`（上游 `#451`／`#338`）。要開新 run：`gh workflow run pages.yml --ref main`。
- 已把 `.github/workflows/pages.yml` 拆成 `build`（checkout + 上傳）與 `deploy` 兩個 job（`3c52c1f`）；`workflow_dispatch` run `53050999483` 驗證成功，finalize 到查詢相隔約 11.6 秒（原本約 0.23 秒），`Found 1 artifact(s)`。`weamind-infra/.github/workflows/pages.yml` 的鏡像也已同步（`e1e3c7f`，`--no-ff` 合併 `66e6d23`），`workflow_dispatch` run `53051264173` 驗證成功：finalize 到查詢約 11 秒、`Found 1 artifact(s)`，線上 `https://kyomind.github.io/weamind-infra/` 200。
- 無未結待辦。

## 失敗與診斷

- run `53015140098`：`upload-pages-artifact@v5` 在 `18:15:03.979Z` finalize artifact `18350651443`（737,003 bytes，digest `0d1a48b0…`）；`deploy-pages@v5` 於 `18:15:04.207Z` 查詢，`18:15:04.329Z` 回 `Found 0 artifact(s)`，gap 約 0.23 秒。前一成功的 run `52944135218`（`0894647`）同版本 action、gap 0.40 秒，`Found 1`。
- 同時段 GitHub status 無 incident；上游 `actions/deploy-pages#451`（同 job upload→deploy 間歇性找不到 artifact）與此簽名相同，屬可見性延遲而非產物問題。
- 產物本身完整：artifact 解開後 `wiki/` 30 檔（24 個 Markdown = 7 頂層 + 17 子頁，另 6 個 json/png/html）與 `git ls-tree -r af9ea7f docs/wiki` 逐檔相同；`wiki/index.html` 的 `DOC_PATHS` 24 筆全部存在、`DOCS_BASE_PATH=''`（掛在 `/wiki/` 下相對路徑正確）；站台根 `docs/site/index.html` 與線上 SHA-256 相同（本次未改 `docs/site`）。

## 結果

- 成功 run `53050291432`（`workflow_dispatch`，`af9ea7f`）：upload 與 deploy 步驟皆 success，deployment `8994948227` success `22:43:29Z`。
- 線上核對：`/WeaMind/wiki/metadata.json` 為 `2026-12-31T18:09:48Z`／`3fa92a2`／`gpt-6.3-astra`；`/wiki/weather_and_user_domain_services.md` 200；舊路徑 `/wiki/application_core.md`、`/wiki/line_bot.md` 已 404（新聚類的正常結果，外部舊連結會失效）。
- 舊版 wiki（`d5bb54d`，22 個 md）的內容仍留在 git 歷史，需要時可由 `af9ea7f^` 取回。
