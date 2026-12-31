# Repo 全庫稽核與 5 條修復

整理日期：2027-01-01

## MEMOS

已對 WeaMind 全 repo 做一次稽核（正確、安全、負載、測試、速度、精簡），Must fix 1 條、Should fix 5 條、Nice to have 6 條。`fix/audit-must-should` 分支的 `1371de0` 修掉其中 5 條（Redis 鎖逾時、分享地址「台灣」前綴、最近查過去重、天氣 DB 錯誤被吞、移除死函式 `record_user_query`）。尚未 merge、push 或部署。其餘 7 條是候選，列在下方，未承諾。

## 已修

- **Redis 鎖**（`app/core/processing_lock.py`）：`redis.from_url` 補 `socket_connect_timeout`／`socket_timeout` 0.5 秒，出錯時清掉 client。修前 Redis 被丟包時每次按鈕動作卡約 2 分鐘、reply token 過期；現在 0.5 秒內 fail-open。
- **地址解析**（`app/weather/location_resolution.py`）：`_from_address` 先移除第一個 `[臺台]灣(?:省)?`。修前 `台灣花蓮縣吉安鄉…` 會被抓成 `灣花蓮縣吉安鄉`、驗證失敗後改用座標最近距離；市級地址不受影響。回歸：`tests/weather/test_location_service.py`。
- **最近查過**（`app/user/service.py`）：`get_recent_queries` 改成在資料庫 `GROUP BY location_id` 取 `MAX(query_time)` 前 5 筆。修前只看最近 100 筆再在 Python 去重，同一地點查 100 次會擠掉其他地點。回歸：`tests/user/test_user.py::test_get_recent_queries_survives_repeated_location_flood`。
- **天氣 DB 錯誤**（`app/weather/service.py`、`app/weather/workflow.py`）：刪掉吞錯的 `get_weather_forecast_by_location`，workflow 直接呼叫 `get_forecasts_by_locations`。修前 DB 錯誤讓使用者看到「無法取得天氣資料」且事件記 success；修後走既有「系統有點忙」回覆並記 `handler_error`。行為改變，看錯誤率的面板會開始跳。回歸：`tests/weather/test_workflow.py::test_forecast_query_failure_propagates`。
- **死函式**：刪 `app/user/service.py::record_user_query`，測試改用直接插入 `UserQuery` 的 helper。
- `docs/Architecture-Code.md` 兩行同步。`docs/wiki/` 是產生檔，仍寫著舊函式名，下次重新產生 wiki 時才會更新。

## 尚未處理（候選，未承諾）

1. ID Token 驗簽路徑沒有路由在用（`app/core/auth.py` 約 400 行、約 600 行測試、`pyjwt`、`cryptography`）。要刪或切換到這條路，需 Kyo 決定。
2. `POST /users/locations` 是 `async def` 卻做同步 DB（`app/user/router.py`），拿掉 `async` 即可。
3. `migrations/env.py` 自己用 `POSTGRES_*` 重組 URL，忽略 `DATABASE_URL` 與 `POSTGRES_PORT`（`docs/wiki/database_migrations.md` 有註記）。
4. `app/line/metrics.py` 的 `normalize_event_type` 與 `normalize_runtime_event_type` 是同一套對應寫兩遍。
5. `InMemoryReplyMessenger`／`SentReply` 測試假物件放在 `app/line/messaging.py`。
6. `app/core/admin_divisions.py` 的單例儀式與多餘的 `initialize_admin_divisions()`。
7. `app/core/config.py` 的 `logs/app.log` 沒有輪替，且與 stdout 重複。

## 驗證

`uv run pytest` 366 passed、`ruff check`、`ruff format --check`、`pyright` 皆通過（pre-commit 亦通過）。新測試在修前程式碼（`HEAD~1`）上 5 條都會失敗，已用臨時 worktree 實測。未跑 bandit、pip-audit，也未在真實 DB／Redis／LINE 環境驗證。
