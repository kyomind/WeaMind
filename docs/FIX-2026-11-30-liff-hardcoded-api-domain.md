# LIFF 地點設定頁寫死舊網域

整理日期：2026-11-30

## MEMOS

- 狀態：已合併（PR #150）、發版 v1.3.2，並於 2026-12-01 部署到 K8s（weamind-infra PR #16，`make deploy`）。
- 2026-12-01 另外發現 Rich Menu「設定地點」按鈕的 URI 也寫死舊網域，已建立新的預設選單改用 LIFF URL（見下方「Rich Menu」）。
- 2026-12-01 Kyo 已在 LINE 實測設定成功，並同意刪除舊的 3 個 Rich Menu，已刪除。
- 2026-12-01 實測儲存時出現「伺服器暫時無法服務」：v1.3.1 起 `LINE_CHANNEL_ID` 為必填，但 K8s 沒設定，`POST /users/locations` 一律回 500。已在 weamind-infra 的 ConfigMap 補上並重新部署（見下方「LINE_CHANNEL_ID」）。
- 2026-12-01 Kyo 在 LINE 實際儲存成功，問題全部解決。
- 下一步：沒有待辦。

## 背景

正式流量已改由 K8s（`k8s.kyomind.tw`）提供服務，堡壘機上的單機服務也改成只接受 Cloudflare 來源，因此 `https://api.kyomind.tw` 現在回 502。Kyo 在 2026-11-30 發現「設定住家、公司」無法使用。

## 原因

- 聊天室送出的設定頁連結用 `settings.BASE_URL` 組成，K8s ConfigMap 已設為 `https://k8s.kyomind.tw`，這段正常。
- `static/liff/location/app.js` 卻寫死 `https://api.kyomind.tw`：載入行政區資料（`/static/data/tw_admin_divisions.json`）與送出設定（`POST /users/locations`）都打到舊網域，頁面因此無法使用。
- 「其他 → ℹ️ 專案介紹」連結也寫死 `api.kyomind.tw`。

## 修正

- `app.js` 改用相對路徑，固定打頁面所在的網域，日後換網域不用再改前端。
- 專案介紹連結改用 `settings.BASE_URL`，測試同步改成 patch `BASE_URL`。
- 以 `scripts/update_liff_version.sh` 更新快取版本號，避免 LINE 內建瀏覽器沿用舊的 `app.js`。

## 驗證

- `uv run pytest`：355 passed。
- `uv run ruff check .`、`ruff format --check .`：通過。
- 修正前實測：`https://api.kyomind.tw/health` 回 502；`https://k8s.kyomind.tw/static/liff/location/index.html` 回 200。

## 部署後驗證（2026-12-01）

- `kubectl rollout status` 成功，2 個新 Pod `1/1 Running`、0 重啟，分別在兩個 worker。
- `https://k8s.kyomind.tw/health` 回 200。
- 線上 `app.js` 版本為 `20261130-2341`，兩個 `fetch` 都是相對路徑。
- `/static/data/tw_admin_divisions.json` 回 200；不帶 token 的 `POST /users/locations` 回 401，代表請求有進到應用的驗證流程。
- 2026-12-01 Kyo 在 LINE App 內實測設定成功。

## Rich Menu（2026-12-01）

- 原因：Rich Menu 的「設定地點」是 URI 動作，不經過後端，網址寫死在 `docs/rich_menu/rich_menu_config.json`（`https://api.kyomind.tw/static/liff/location/index.html`）並已上傳到 LINE。修正 `app.js` 與 postback 都不會影響它。
- 修正：URI 改為 LIFF URL `https://liff.line.me/2007938807-GQzRrDoy`，由 LINE 導向後台的 LIFF Endpoint URL；日後換網域只需改後台，不必重建選單。
- 套用：`make upload IMAGE=docs/rich_menu/rich_menu.png` 建立 `richmenu-9fecb5cb6bd44c84249eea2993ac97d0` 並設為預設。圖片與舊預設選單的 SHA-256 相同，版面不變。
- 驗證：LINE API 回報的預設選單即為新 ID，6 個動作與設定檔一致；`https://liff.line.me/2007938807-GQzRrDoy` 回 200。
- 改用 LIFF URL 後，頁面依 LIFF app 的 Size 開啟；原本是 Compact（只佔下半部），2026-12-01 在 LINE Developers（LIFF → WeaMind 地點設定 → Size）改為 Full，恢復全頁。
- `make upload*` 原本會因 `ModuleNotFoundError: No module named 'app'` 失敗，已在 Makefile 補 `PYTHONPATH=.`。
- `scripts/check_liff_health.sh` 的檢查網址也改為 `k8s.kyomind.tw`。
- 舊選單 `richmenu-7dae5b21b98c6c67847aed1beadd10c6`（前一個預設）、`richmenu-892062fd07c9f2da12e5a3262ff842ae`、`richmenu-133053dd2e7375a8ab18ced0deb51708` 已以 `make upload-delete` 刪除；`make upload-list` 只剩 `richmenu-9fecb5cb6bd44c84249eea2993ac97d0`。

## LINE_CHANNEL_ID（2026-12-01）

- 現象：LIFF 頁面能載入，但按「確認」顯示「伺服器暫時無法服務，請稍後再試」。Pod 日誌：`LINE_CHANNEL_ID is not configured; cannot verify LINE Access Token`，並回 500。
- 原因：v1.3.1 的權杖驗證要求 `LINE_CHANNEL_ID`（LINE Login channel ID，用來比對權杖的 `client_id`），缺少時一律回 500；`weamind-config` 與 `weamind-secret` 都沒有這個 key。這段原本被舊網域的問題蓋住，直到前端改打 K8s 才浮現。
- 修正：weamind-infra 在 `manifests/configmap.yaml` 加上 `LINE_CHANNEL_ID: "2007938807"`（公開值，已出現在 LIFF ID），`kubectl apply` 後執行 `rollout restart`。主紀錄在 weamind-infra 的 `CHANGELOG.md` `[Unreleased]`。
- 驗證：新 Pod 2 個 `1/1 Running`，`printenv LINE_CHANNEL_ID` 有值；帶無效 token 的 `POST /users/locations` 由 500 變為 401。

## 限制

- `app/core/config.py` 的 `BASE_URL` 原本預設為 `https://api.kyomind.tw`。單機版 app 已停用，2026-12-01 改為必填、沒有預設值（PR #151），漏設時啟動就會失敗，不會再悄悄連到舊網域。正式環境由 K8s ConfigMap 提供；WeaMind 是 LINE webhook server，不在本機執行，測試則在 `tests/` 內自行設定。
- LIFF Endpoint URL 屬 LINE Developers 後台設定，不在 repo 內。2026-11-30 檢查時仍是 `https://api.kyomind.tw/static/liff/location/index.html`，已改為 `https://k8s.kyomind.tw/static/liff/location/index.html`（位置：LINE Developers → WeaMind 設定地點 channel → LIFF → WeaMind 地點設定 → Endpoint URL）。日後切換網域時，這裡要跟 ConfigMap 的 `BASE_URL` 一起改。
