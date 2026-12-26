# 避免閒置連線失效讓下一次天氣查詢失敗

整理日期：2026-12-26

## MEMOS

`app/core/database.py` 的共用 engine 已在本機啟用 `pool_pre_ping=True`。隔離 PostgreSQL 測試確認，取到已失效的連線時，第一筆查詢即可成功。尚未部署，正式環境斷線原因未明。部署後應比對閒置後首筆業務查詢的結果，不能只看 webhook HTTP 200。

## 事件與判斷

台灣時間 15:01:30，「查住家」在 `app/weather/workflow.py` 的 `query_preset` 讀取使用者時拋出 `OperationalError: server closed the connection unexpectedly`。同一 Pod 前一次天氣查詢在 13:35:27，15:02:46 已能成功查詢。事後資料庫仍保留最後活動時間為 13:35:27 的 idle session；同一來源另有 15:02:46 建立的新 session，該 Pod 當時只見一條已連線的資料庫 socket。這與兩端連線狀態不一致相符，但無法回溯證實失敗當下使用的 session 或斷線位置。

## 本機回歸驗證

使用一次性 PostgreSQL 17.5，將 `DATABASE_URL` 指向該容器。透過實際 `SessionLocal` 分兩次查 `SELECT pg_backend_pid()`，每次關閉 Session，確認重用同一 backend。僅在隔離測試庫用獨立管理連線執行 `pg_terminate_backend(pid, 3000)`，確認成功後再開 Session 查詢，不做應用層重試。

- 修正前：下一筆查詢拋出 `OperationalError`（`AdminShutdown`）。這模擬閒置連線失效，並非重現正式環境的斷線原因。
- 修正後：獨立執行三輪，首筆均取得新 PID，下一筆均重用新 PID。容器已移除。
- `uv run pytest -q --tb=short`：364 passed（SQLite）；`uv run ruff check app/core/database.py` 通過。

代價是重用連線時多一次存活檢查。它不會重跑交易，也不能處理查詢途中斷線或資料庫持續不可用。
