[![WeaMind CI](https://github.com/kyomind/WeaMind/actions/workflows/ci.yml/badge.svg)](https://github.com/kyomind/WeaMind/actions/workflows/ci.yml)
[![CodeQL](https://github.com/kyomind/WeaMind/actions/workflows/codeql.yml/badge.svg)](https://github.com/kyomind/WeaMind/actions/workflows/codeql.yml)
[![codecov](https://codecov.io/gh/kyomind/WeaMind/branch/main/graph/badge.svg)](https://codecov.io/gh/kyomind/WeaMind)
[![SonarCloud](https://sonarcloud.io/api/project_badges/measure?project=kyomind_WeaMind&metric=sqale_rating)](https://sonarcloud.io/summary/overall?id=kyomind_WeaMind)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with pyright](https://microsoft.github.io/pyright/img/pyright_badge.svg)](https://microsoft.github.io/pyright/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

# WeaMind

> A smart LINE Bot for Taiwan weather updates.

| 📖 English | 📚 Wiki | 🚀 K8s 部署 | 📝 系列文章 |
| --- | --- | --- | --- |
| [README.en.md](README.en.md) | [WeaMind Wiki](https://kyomind.github.io/WeaMind/wiki/) | [weamind-infra](https://github.com/kyomind/weamind-infra) | [文章清單](https://blog.kyomind.tw/weamind-series/) |

WeaMind 是一個智慧天氣 LINE Bot，透過簡單的操作或文字查詢，提供即時台灣天氣資訊。

本服務完全**免費**，歡迎[贊助我一杯咖啡](https://portaly.cc/kyomind/support)，或點擊右上角的 ⭐️ 支持我。

## 快速導覽

- [使用說明](#使用說明)
  - [智慧文字搜尋](#1-智慧文字搜尋)
  - [設定住家、公司](#2-設定住家公司一鍵查詢天氣)
  - [快速重複查詢](#3-快速重複查詢)
  - [地圖查詢](#4-地圖查詢)
  - [天氣地圖](#5-天氣地圖)
  - [加入好友](#加入好友開始使用)
- [開發者技術亮點](#開發者技術亮點)
  - [Fast ACK Webhook 架構](#fast-ack-webhook-架構)
  - [Redis 分散式鎖](#redis-分散式鎖)
  - [Domain-Driven Design 架構](#domain-driven-design-架構)
  - [pytest 單元測試體系](#pytest-單元測試體系)
  - [現代化開發工具](#現代化開發工具)
  - [CI/CD Pipeline](#cicd-pipeline)
- [專案結構](#專案結構)

## 使用說明

加入 WeaMind 為好友後，點擊聊天視窗下方的「功能選單」即可開始使用。

![WeaMind 功能選單](docs/rich_menu/rich_menu.png)

### 1. 智慧文字搜尋
- 直接輸入「二級行政區」名稱，例如「`大安區`」、「`水上`」、「`中壢`」，就能快速查詢。
- 系統會自動識別地點並回傳天氣資訊。

### 2. 設定住家、公司，一鍵查詢天氣
- 透過「`設定地點`」功能，預先設定常用地址。
- 點擊「`查住家`」或「`查公司`」即可立即查詢天氣。

### 3. 快速重複查詢
- 「`最近查過`」會記錄您最近查詢的 **5 個地點**（不含住家與公司）。
- 點擊即可重新查詢，無需重複輸入。

### 4. 地圖查詢
- 點擊「`地圖查詢`」開啟 LINE 地圖介面。
- 在地圖上選擇任意位置，系統會自動查詢該地點的天氣。
- 不限於目前所在位置，可查詢台灣境內其他地點的天氣。

### 5. 天氣地圖
- 點擊「`天氣地圖`」會用外部瀏覽器開啟[網頁版天氣地圖](https://k8s.kyomind.tw/map/)。
- 瀏覽全台各縣市與鄉鎮市區的降雨預報，並可釘選常看的地點。

## 加入好友，開始使用

1. 掃描下方 QR Code（推薦）或搜尋 LINE ID `@370ndhmf` 加入 WeaMind。
2. 點擊功能選單即可開始查詢。

立即體驗智慧天氣查詢！

![WeaMind QR Code](https://img.kyomind.tw/wea-qrcode-min-20250929-223022.png)

---

## 開發者技術亮點

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/weamind-architecture-dark.png">
  <img alt="WeaMind Architecture" src="docs/weamind-architecture.png">
</picture>

[HTML 網頁版](https://kyomind.github.io/WeaMind/)

### Fast ACK Webhook 架構
- **驗簽後 ACK**：Webhook Handler 驗證簽章後先回應 LINE Platform，再由背景任務處理事件並回覆用戶。
- **非阻塞設計**：使用 FastAPI `BackgroundTasks` 處理業務邏輯，不阻塞 webhook 回應。

### Redis 分散式鎖
- **防止重複處理**：用短期鎖避免快速連點，鎖定秒數由 `PROCESSING_LOCK_TTL_SECONDS` 設定。
- **異常降級策略**：Redis 異常時核心服務繼續運作。
- **選擇性加鎖**：僅對按鈕操作加鎖，文字查詢不受影響。

### Domain-Driven Design 架構
- **領域模組劃分**：`core`（基礎設施）、`user`（使用者管理）、`line`（LINE Bot）、`weather`（天氣服務）。
- **職責分層實踐**：依模組職責切分路由、業務服務與資料模型（如 `router.py`、`service.py`、`models.py` 與領域專用模組），維持清晰的邊界分離。

### pytest 單元測試體系
- **完整模組覆蓋**：測試結構對應 `app/`，涵蓋 `core`、`line`、`weather`、`user` 各模組（即時覆蓋率見頁首 Codecov 徽章）。
- **獨立測試環境**：SQLite 記憶體資料庫 + fixtures，每個測試獨立運行不互相干擾。
- **Codecov 監控**：向 `main` 提交 PR 時上傳覆蓋率報告，Dependabot 的 PR 除外。

### 現代化開發工具
- **uv 套件管理**：統一的 Python 套件與虛擬環境管理，所有指令使用 `uv run` 執行。
- **Ruff 檢查與格式化**：取代 Pylint、Black、isort 的全方位工具。
- **Pyright 型別檢查**：100% Type Hints 覆蓋，確保型別安全。
- **pre-commit 自動化**：Git commit 前自動執行格式化與檢查。
- **安全掃描工具**：Bandit（靜態安全分析）、pip-audit（CVE 檢查）、detect-secrets（敏感資料防護）。

### CI/CD Pipeline
- **自動化品質檢查**：推送至 `main` 或向 `main` 提交 PR 時，執行 Ruff、Pyright、Bandit、pip-audit 與 pytest。
- **Image 建置與發布**：main 分支在 CI 成功後自動發布 `latest` image 到 [GHCR](https://github.com/kyomind/WeaMind/pkgs/container/weamind)（支援 amd64/arm64）；推送 `v*` tag 時則由 release workflow 發布語意化版本 tags，例如 `1.2.2`、`1.2`、`1`。
- **三重安全掃描**：主 CI 流程 + CodeQL（程式碼安全掃描）+ SonarCloud（技術債與品質監控）。
- **Release 驅動的 CD 流程**：遵循 [Semantic Versioning](https://semver.org/)，Git tag 會自動發布正式版 image，並對 [weamind-infra](https://github.com/kyomind/weamind-infra) 建立版本更新 PR，完成 app repo 在 CD 中應負責的交付流程。

## 專案結構

這個 repo 負責 LINE Bot。想了解它如何讀取獨立 ETL 服務寫入的天氣資料，請看[系統架構](docs/Architecture.md)。追查請求流程時，可從 [FastAPI 入口與路由註冊](app/main.py) 開始，再對照[模組分工](docs/Architecture-Code.md)。AI 協作規則見 [AGENTS.md](AGENTS.md)。

| 目錄 | 說明 |
| --- | --- |
| `app/` | FastAPI 應用程式（`core`、`line`、`user`、`weather`） |
| `tests/` | 對應 `app/` 結構的 pytest 單元測試 |
| `migrations/` | Alembic 資料庫遷移腳本 |
| `static/` | LIFF 前端資源與台灣行政區靜態資料 |
| `redis/` | 正式環境 Redis ACL 範本與說明 |
| `scripts/` | 維運、發布與 Rich Menu 管理腳本 |
| `docs/` | 系統架構、Rich Menu 設計與專案紀錄 |

- **執行測試**：`uv run pytest`
- **正式部署**：服務運行於 Kubernetes 叢集，部署與基礎設施設定請見 [weamind-infra](https://github.com/kyomind/weamind-infra)。

---

進一步了解：
- 專案介紹：[WeaMind 專案解析：從單機 LINE Bot 到 K8s 叢集](https://blog.kyomind.tw/weamind)
- 系列文章：[WeaMind 系列文章](https://blog.kyomind.tw/weamind-series/)
