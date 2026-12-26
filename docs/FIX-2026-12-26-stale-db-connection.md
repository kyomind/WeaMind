# 避免閒置連線失效讓下一次天氣查詢失敗

整理日期：2026-12-26

## MEMOS

2026-12-26：`app/core/database.py` 的共用 engine 已啟用 `pool_pre_ping=True`（`f30d8e2`），隨 `v1.5.1` 上線。隔離 PostgreSQL 測試確認閒置連線失效後首筆查詢可成功；正式環境已驗證一般查詢，尚未驗證長時間閒置後的 LINE 首筆查詢。原始斷線原因未明。

## 事件與判斷

台灣時間 15:01:30，「查住家」在 `app/weather/workflow.py` 的 `query_preset` 讀取使用者時拋出 `OperationalError: server closed the connection unexpectedly`。同一 Pod 前一次天氣查詢在 13:35:27，15:02:46 已能成功查詢。事後資料庫仍保留最後活動時間為 13:35:27 的 idle session；同一來源另有 15:02:46 建立的新 session，該 Pod 當時只見一條已連線的資料庫 socket。這與兩端連線狀態不一致相符，但無法回溯證實失敗當下使用的 session 或斷線位置。

事發時 PostgreSQL 未重啟，該時段日誌只有正常 checkpoint，未設定閒置 session 逾時。連線與斷線日誌未啟用，不能因此排除個別連線中斷。若再發生，先對照同一 Pod 的首筆業務查詢、例外與資料庫 session 時間，區分取用連線時失效和查詢途中斷線。Webhook HTTP 200 只代表收到事件。

## 本機回歸驗證

使用一次性 PostgreSQL 17.5，將 `DATABASE_URL` 指向該容器。透過實際 `SessionLocal` 分兩次查 `SELECT pg_backend_pid()`，每次關閉 Session，確認重用同一 backend。僅在隔離測試庫用獨立管理連線執行 `pg_terminate_backend(pid, 3000)`，確認成功後再開 Session 查詢，不做應用層重試。

- 修正前：下一筆查詢拋出 `OperationalError`（`AdminShutdown`）。這模擬閒置連線失效，並非重現正式環境的斷線原因。
- 修正後：獨立執行三輪，首筆均取得新 PID，下一筆均重用新 PID。容器已移除。
- `uv run pytest -q --tb=short`：364 passed（SQLite）；`uv run ruff check app/core/database.py` 通過。

代價是重用連線時多一次存活檢查。它不會重跑交易，也不能處理查詢途中斷線或資料庫持續不可用。

## 上線驗證

`weamind-infra` PR #34 合併後，Argo CD 自動同步至 `b62f36a`，狀態為 `Synced`、`Healthy`。`make rollout` 通過，兩個 app Pod 都使用 `1.5.1`、Ready 且零重啟。兩次 `GET /weather/forecasts?county=臺北市` 分別由不同 Pod 回應 HTTP 200；抽查的回應中，12 個行政區都有預報。
