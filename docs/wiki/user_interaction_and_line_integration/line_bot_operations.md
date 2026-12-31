# LINE Bot 圖文選單管理與地點設定健康檢查

維護 [LINE 使用者互動](../user_interaction_and_line_integration.md)時，使用 `scripts/rich_menu_manager.py` 管理 LINE 帳號上的圖文選單，使用 `scripts/check_liff_health.sh` 檢查地點設定頁面與 LIFF SDK。兩支腳本可獨立執行。**建立選單只有加上 `--set-default` 才會切換帳號預設選單**，健康檢查則只會讀取公開網址。

## 元件與操作範圍

```mermaid
flowchart LR
    Config["選單設定與圖片"] --> Manager["圖文選單管理腳本"]
    Settings["應用程式設定"] -->|提供存取權杖| Manager
    Manager -->|建立、查詢、刪除與設定預設值| Api["LINE 管理 API"]
    Manager -->|上傳圖片| Data["LINE 資料 API"]
    Api -->|設定互動區域| Menu["聊天室圖文選單"]
    Data -->|提供底圖| Menu
    Menu -->|回傳按鈕資料| Bot["WeaMind 事件處理"]
    Menu -->|開啟地點設定| Liff["LIFF 入口"]
    Liff --> Page["地點設定靜態頁面"]
    Check["健康檢查腳本"] -->|讀取兩次| Page
    Check -->|讀取一次| Sdk["LINE 託管的 LIFF SDK"]
```

管理腳本透過 `httpx` 直接呼叫 LINE。修改儲存庫中的圖片或設定檔後，要執行建立流程才會把新版送到 LINE。地點設定頁面則由 `app/main.py` 掛載在 `/static`，更新方式見[容器與執行環境部署](../release_and_deployment/containerization_and_runtime_deployment.md)。

## 核對選單與按鈕行為

`load_rich_menu_config()` 依腳本位置讀取 `docs/rich_menu/rich_menu_config.json`。目前選單名稱為 `WeaMind Main Menu`，聊天欄文字為「選單」。底圖大小為 2500 × 1686 像素，分成兩列三欄。圖片決定使用者看到的內容，`areas[].bounds` 與 `areas[].action` 決定點擊結果。

| 位置 | 使用者操作 | 類型 | 送出的資料或開啟的網址 |
| --- | --- | --- | --- |
| 左上 | 查住家天氣 | `postback` | `action=weather&type=home` |
| 中上 | 查公司天氣 | `postback` | `action=weather&type=office` |
| 右上 | 查看最近查過的地點 | `postback` | `action=recent_queries` |
| 左下 | 開啟地點設定 | `uri` | `https://liff.line.me/2007938807-GQzRrDoy` |
| 中下 | 開啟 LINE 位置選擇器 | `uri` | `https://line.me/R/nv/location/` |
| 右下 | 用外部瀏覽器開啟天氣地圖 | `uri` | `https://k8s.kyomind.tw/map/?openExternalBrowser=1` |

上排的 `displayText` 是聊天室顯示的文字。`app/line/postback.py` 解析的是 `data`，變更參數時需同步核對 [Webhook 與事件處理](line_webhook_and_event_processing.md)。下排直接開啟網址，點擊當下不會送出上排的回傳事件。天氣地圖由獨立的 `weamind-web` 提供，部署分工見 `docs/adr/0001-separate-web-repo-same-host.md`。

## 建立與切換圖文選單

從儲存庫根目錄執行下列指令。`pyproject.toml` 要求 Python 3.12 以上並列出 `httpx` 依賴。管理腳本匯入時就會載入 `app.core.config.settings`，連列出選單也需要通過設定驗證。先確認環境變數或 `.env` 中的 `LINE_CHANNEL_ACCESS_TOKEN` 屬於目標帳號。其他必要欄位見[核心基礎設施](../shared_application_and_persistence_foundation/core_infrastructure.md)。

先列出既有選單，記錄要保留的 ID。清單只顯示 `richMenuId`、`name` 和 `chatBarText`，無法從輸出判斷哪一份是預設選單。

```bash
uv run python -m scripts.rich_menu_manager list
```

**以下兩種建立方式擇一執行。** 每次 `create` 都會申請新 ID。若只想建立並上傳圖片，保留原本的預設選單，可執行

```bash
uv run python -m scripts.rich_menu_manager create --image docs/rich_menu/rich_menu.png
```

若要在上傳成功後立即切換帳號預設選單，可執行

```bash
uv run python -m scripts.rich_menu_manager create --image docs/rich_menu/rich_menu.png --set-default
```

命令列沒有單獨上傳圖片或將既有 ID 設為預設的子命令。若已建立一份選單，再執行第二條指令會建立另一份。設定檔中的 `selected: true` 也不會觸發 `set_default_rich_menu()`。

### 請求順序與失敗處理

下圖的路徑皆相對於各主機的 `/v2/bot`。兩個主機都使用同一組 Bearer 權杖。圖中的 `{id}` 代表建立時取得的 `richMenuId`。

```mermaid
sequenceDiagram
    participant M as 管理腳本
    participant A as 管理端 api.line.me
    participant D as 圖片端 api-data.line.me
    M->>A: POST /richmenu 送出選單設定
    A-->>M: 回傳 richMenuId
    M->>M: 檢查圖片路徑
    opt 圖片存在
        M->>D: POST /richmenu/{id}/content 上傳 PNG
        D-->>M: 回傳上傳結果
    end
    alt 圖片不存在或上傳函式回傳失敗
        M->>A: DELETE /richmenu/{id} 嘗試清理新選單
    else 圖片上傳成功
        opt 指定 --set-default
            M->>A: POST /user/all/richmenu/{id} 切換預設選單
            A-->>M: 回傳切換結果
        end
    end
```

| 停止位置 | 腳本行為 | 維護者應確認的事項 |
| --- | --- | --- |
| 建立選單 | `create_rich_menu()` 遇到 `httpx.HTTPError` 回傳 `None`。若回應缺少 ID，也會停止 | 查看錯誤紀錄。若請求逾時，重試前先用 `list` 核對遠端狀態 |
| 上傳圖片 | 找不到檔案或發生 HTTP 錯誤時，嘗試刪除新 ID，未檢查刪除結果 | 重新列出選單，確認該 ID 是否仍存在。腳本只檢查路徑是否存在，不驗證圖片格式、尺寸或容量 |
| 切換預設選單 | 切換失敗時保留已上傳圖片的新選單 | 從建立紀錄找出新 ID，確認實際生效的選單後再決定是否重試或清理 |

設定檔讀取、JSON 解析和本機檔案讀取例外不在 `httpx.HTTPError` 的處理範圍內。例如圖片存在卻無法讀取時，程式可能在建立選單後中斷，跳過清理。

### 驗收與清理

1. 記下成功訊息中的新 ID。若已切換預設選單，在 LINE 聊天室確認底圖與六個點擊區域相符，逐一核對上表中的結果。
2. 再執行 `list`。這會呼叫 `GET /v2/bot/richmenu/list`。若顯示「沒有找到 Rich Menu」，先檢查錯誤紀錄，因為查詢失敗和空清單都可能產生相同訊息。
3. 確認舊選單已無需保留後，將下方的 `MENU_ID` 換成已核對的舊 ID。**刪除無法復原**，切換預設選單本身不會刪除舊選單。

```bash
uv run python -m scripts.rich_menu_manager delete --rich-menu-id MENU_ID
```

管理腳本的 `main()` 在多個失敗分支只印出訊息後返回，程序仍可能以狀態碼 `0` 結束。自動化作業需一併檢查成功訊息、錯誤紀錄與遠端結果。

## 檢查地點設定頁面

在具備 Bash、`curl` 和 `grep` 的環境執行以下指令。腳本使用寫在檔案內的固定網址，調整應用程式的 `BASE_URL` 不會改變檢查目標。

```bash
bash scripts/check_liff_health.sh
```

- `LIFF_URL` 為 `https://k8s.kyomind.tw/static/liff/location/index.html`。
- `LIFF_SDK_URL` 為 `https://static.line-scdn.net/liff/edge/2/sdk.js`。

```mermaid
flowchart TD
    A{"首次讀取地點設定頁面成功？"} -->|是| B{"讀取 LIFF SDK 成功？"}
    B -->|是| C{"再次讀取頁面時找到「地點設定」？"}
    A -->|否| F["顯示失敗步驟並以狀態碼 1 結束"]
    B -->|否| F
    C -->|否| F
    C -->|是| P["顯示全部通過並以狀態碼 0 結束"]
```

前兩步使用 `curl -f -s -o /dev/null`，捨棄回應內容，也沒有使用 `-L` 跟隨重新導向。第三步重新發送請求，以 `grep -q "地點設定"` 搜尋原始 HTML。若只有第三步失敗，請檢查第二次頁面請求的回應、重新導向與頁面文案。

**全部通過仍無法確認使用者能儲存地點。** 腳本跳過選單中的 LIFF 入口，也不執行 JavaScript。若檢查通過但使用者仍遇到問題，請從 LINE 左下角按鈕進入，依[地點設定前端](liff_location_settings_frontend.md)核對初始化、登入與送出流程。若已送出但儲存失敗，再查閱[使用者管理與查詢紀錄](../weather_and_user_domain_services/user_management_and_query_history.md)。
