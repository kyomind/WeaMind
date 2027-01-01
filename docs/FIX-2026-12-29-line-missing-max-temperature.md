# LINE 預報缺少最高溫時顯示 None°

整理日期：2026-12-29

## MEMOS

已修正 [LINE 預報格式](../app/line/weather_presentation.py)。有預報但缺少最高溫時，該時段顯示 `🌡️無資料`，其餘欄位照常顯示。2027-01-02 隨 `v1.5.2` 上線，正式 LINE 回覆尚未遇到缺值案例可驗證。整份預報為空仍沿用[原本的回覆](wiki/user_interaction_and_line_integration/line_messaging_and_presentation.md)。

## 原因與驗證

`wea-data/tests/test_transform.py` 的「多雲。」案例可產生 `max_temperature=None`。[ForecastData](../app/weather/workflow.py) 允許此值，但 `_format_forecast` 直接把它和 `°` 串在一起。現在只對 `None` 顯示「無資料」，避免把零度當成缺值。

執行 `uv run pytest tests/line/test_weather_presentation.py -k distinguishes_missing_temperature`，修正前實際輸出 `🌡️None°💧0%`，修正後為 `🌡️無資料💧0%`。同一則回覆的 `0°` 和 `-2°` 維持不變。全套本機測試 365 項通過，未連線驗證正式 LINE 回覆。
