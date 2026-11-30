# LIFF 地點設定頁寫死舊網域

整理日期：2026-11-30

## MEMOS

- 狀態：修正已在 `fix/liff-same-origin-api` 分支提交，尚未合併、發版或部署。
- 下一步：合併後發版，再到 `weamind-infra` 更新映像版本並部署；部署後在 LINE 實測「設定住家／公司」。LIFF Endpoint URL 已於 2026-11-30 改好（見下方）。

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

## 限制

- `app/core/config.py` 的 `BASE_URL` 預設值仍是 `https://api.kyomind.tw`，正式環境由 ConfigMap 覆寫，因此保留不動。
- LIFF Endpoint URL 屬 LINE Developers 後台設定，不在 repo 內。2026-11-30 檢查時仍是 `https://api.kyomind.tw/static/liff/location/index.html`，已改為 `https://k8s.kyomind.tw/static/liff/location/index.html`（位置：LINE Developers → WeaMind 設定地點 channel → LIFF → WeaMind 地點設定 → Endpoint URL）。日後切換網域時，這裡要跟 ConfigMap 的 `BASE_URL` 一起改。
