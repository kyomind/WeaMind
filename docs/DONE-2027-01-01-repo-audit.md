# Repo 全庫稽核與後續修復

整理日期：2027-01-01

## MEMOS

- 2027-01-02：兩輪修復已隨 `v1.5.2` 上線（`weamind-infra` PR #42）。兩個正式 Pod 的資料庫連線、Redis 鎖與公開預報 API 均正常，pip-audit、Bandit 在 CI 通過。分享位置、最近查過與 LIFF 登入尚未用真實 LINE 帳號驗證。在 Pod 內測 Redis 鎖要用 `processing:user:` 前綴，其他鍵名會被 Redis ACL 拒絕並 fail-open，看起來像鎖失效。
- 2027-01-01 第一輪：全 repo 稽核（正確、安全、負載、測試、速度、精簡），Must fix 1 條、Should fix 5 條、Nice to have 6 條。`1371de0` 修掉其中 5 條（Redis 鎖逾時、分享地址「台灣」前綴、最近查過去重、天氣 DB 錯誤被吞、移除死函式 `record_user_query`）。
- 2027-01-01 第二輪：使用者指示其餘全部照做，`177b11f` 完成下列 7 條。`docs/Architecture-Code.md` 已同步；`docs/wiki/` 於同日用 codewiki 2.0.0（`codewiki generate --update -o docs/wiki`，gpt-6.3-astra）重生成：131 個 commit、20 個 app 檔的落差讓 updater 判定 fallback full build，模組樹重新聚類（8 模組 → 6 模組，24 個 Markdown），另以 `HTMLGenerator` 補產 `index.html`。
- 程式與 repo 紀錄已收尾，Pages 也已在同日晚間補部署成功（`workflow_dispatch` run `53050291432`，線上 `/wiki/` 已是新版）。失敗與診斷的經過見 `docs/DONE-2027-01-01-pages-deploy-race.md`。

## 第一輪已修

- **Redis 鎖**（`app/core/processing_lock.py`）：`redis.from_url` 補 `socket_connect_timeout`／`socket_timeout` 0.5 秒，出錯時清掉 client。修前 Redis 被丟包時每次按鈕動作卡約 2 分鐘、reply token 過期；現在 0.5 秒內 fail-open。
- **地址解析**（`app/weather/location_resolution.py`）：`_from_address` 先移除第一個 `[臺台]灣(?:省)?`。修前 `台灣花蓮縣吉安鄉…` 會被抓成 `灣花蓮縣吉安鄉`、驗證失敗後改用座標最近距離；市級地址不受影響。回歸：`tests/weather/test_location_service.py`。
- **最近查過**（`app/user/service.py`）：`get_recent_queries` 改成在資料庫 `GROUP BY location_id` 取 `MAX(query_time)` 前 5 筆。修前只看最近 100 筆再在 Python 去重，同一地點查 100 次會擠掉其他地點。回歸：`tests/user/test_user.py::test_get_recent_queries_survives_repeated_location_flood`。
- **天氣 DB 錯誤**（`app/weather/service.py`、`app/weather/workflow.py`）：刪掉吞錯的 `get_weather_forecast_by_location`，workflow 直接呼叫 `get_forecasts_by_locations`。修前 DB 錯誤讓使用者看到「無法取得天氣資料」且事件記 success；修後走既有「系統有點忙」回覆並記 `handler_error`。回歸：`tests/weather/test_workflow.py::test_forecast_query_failure_propagates`。
- **死函式**：刪 `app/user/service.py::record_user_query`，測試改用直接插入 `UserQuery` 的 helper。

## 第二輪已完成

- **ID Token 路徑**（`app/core/auth.py`）：刪除 `verify_line_id_token`、JWKS 快取與 `get_current_line_user_id`，`auth.py` 523 → 139 行；移除 `pyjwt`、`cryptography` 依賴（`uv.lock` 同步移除）與 `ENABLE_ID_TOKEN_SIGNATURE_VERIFICATION` 設定；刪兩個 ID Token 測試檔。`LINE_CHANNEL_ID` 仍為 access token 驗證所需。
- **LIFF 路由**（`app/user/router.py`）：`set_user_location` 改同步 `def`，DB 工作不再佔 event loop。
- **Alembic**（`migrations/env.py`）：`sqlalchemy.url` 改用 `settings.database_url`，與 app 一致（含 `DATABASE_URL` 與 `POSTGRES_PORT`）。
- **metrics**（`app/line/metrics.py`）：兩個正規化函式共用 `_label(event_type, message_type)`。
- **測試假物件**：`SentReply`、`InMemoryReplyMessenger` 從 `app/line/messaging.py` 移到 `tests/line/reply_double.py`，四個測試檔改 import。
- **行政區**（`app/core/admin_divisions.py`）：拿掉 `__new__` 單例與 `initialize_admin_divisions()`，改為模組層單一實例；`app/main.py`、`tests/weather/conftest.py` 的相關呼叫移除。
- **log 檔**（`app/core/config.py`）：`logs/app.log` 改用 `RotatingFileHandler`（1 MB × 3 備份）；`tests/core/test_logging.py` 改 mock 它。

## 驗證

- 第一輪：`uv run pytest` 366 passed、`ruff check`、`ruff format --check`、`pyright` 全過；5 條新／改測試在修前程式碼（`HEAD~1`）上都會失敗（臨時 worktree 實測）。
- 第二輪：`uv run pytest` 343 passed、`ruff check`、`ruff format --check`、`pyright`、pre-commit 全過。`ruff` 直接指定 `migrations` 路徑會無視 exclude；實測時誤改 `migrations/versions/*`，已還原，之後只格式化 `app tests`。
- 兩輪當時都未在本機跑 bandit、pip-audit，也未在真實 DB／Redis／LINE 環境驗證；上線後的結果見 MEMOS。
