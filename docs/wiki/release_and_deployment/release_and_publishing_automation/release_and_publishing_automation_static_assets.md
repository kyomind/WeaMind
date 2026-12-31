# 靜態資源版本更新與文件網站部署

WeaMind 的架構圖與 CodeWiki 由 GitHub Pages 發布。LIFF 地點設定頁、使用說明與關於頁則由 FastAPI 從 `/static` 提供。修改文件時，檢查 Pages 工作流程即可。修改應用程式的靜態檔案時，還要確認新版檔案已隨服務上線，以及瀏覽器實際收到哪個版本。

## 發布路徑與元件分工

```mermaid
flowchart TD
    Site["docs/site/ 架構圖"] --> Bundle["文件網站成品"]
    Wiki["docs/wiki/"] -->|複製到 docs/site/wiki| Bundle
    Bundle -->|上傳與部署| Pages["GitHub Pages"]
    Make["Makefile"] -->|make update-liff-version| Liff["scripts/update_liff_version.sh"]
    Make -->|make update-static-version| Static["scripts/update_static_pages_version.sh"]
    Liff -->|改寫資源網址與註解| Files["工作目錄中的 static/"]
    Static -->|更新頁面版本標記| Files
    Files -->|提交後建置| Image["應用程式映像"]
    Image -->|部署新版服務| App["FastAPI 的 /static 掛載點"]
    Files -->|本機開發時掛載| App
```

`.github/workflows/pages.yml` 不執行兩支版本腳本。兩支腳本也只改寫本機檔案，不會提交、建置或部署。它們使用的時間戳與[專案版本及 Git 標籤](release_and_publishing_automation_versioning.md)各自獨立。完整發布流程見[發布自動化](../release_and_publishing_automation.md)。

## 文件網站如何部署

`.github/workflows/pages.yml` 的 `Deploy diagram to Pages` 工作流程有兩種入口。推送到 `main` 時，變更須涵蓋 `docs/site/**` 或 `docs/wiki/**` 才會自動觸發。維護者也可透過 `workflow_dispatch` 手動執行。只修改 `static/**` 或工作流程檔本身不會觸發這項自動部署。

```mermaid
sequenceDiagram
    participant G as GitHub Actions
    participant D as 部署作業 deploy
    participant A as 網站成品儲存區
    participant P as GitHub Pages
    G->>D: 符合推送條件或手動執行
    D->>D: 以 actions/checkout@v7 取出原始碼
    D->>D: 執行 cp -r docs/wiki docs/site/wiki
    D->>A: 以 actions/upload-pages-artifact@v5 上傳 docs/site
    D->>P: 以 actions/deploy-pages@v5 部署網站成品
    P-->>D: 回傳網站網址 page_url
    D-->>G: 設定 github-pages 環境網址
```

`deploy` 在 `ubuntu-latest` 執行。架構圖沿用 `docs/site/index.html`，CodeWiki 位於網站根目錄下的 `wiki/`。即使只改動一個目錄，每次仍上傳整個 `docs/site`。複製只發生在執行器的工作目錄，工作流程沒有產生 Wiki 首頁、轉換 Markdown 或將副本寫回儲存庫的步驟。

| 設定 | 維護時的意義 |
| --- | --- |
| `contents: read`、`pages: write`、`id-token: write` | 作業可讀取儲存庫、部署 Pages 並要求身分權杖。 |
| `group: pages`、`cancel-in-progress: true` | 同群組的新執行會取消進行中的執行。連續推送時，應追蹤最新一次部署。 |
| `github-pages` | 環境網址取自 `steps.deployment.outputs.page_url`。從這個網址檢查首頁與其下的 `wiki/`，可保留專案網站的路徑前綴。 |

## 應用程式如何更新靜態檔案

從儲存庫根目錄執行下列目標。`Makefile` 明確使用 `zsh` 呼叫腳本。兩支腳本都以 `date +"%Y%m%d-%H%M"` 取得執行環境的當地時間，每次執行共用一個精確到分鐘的值。同一分鐘重跑可能得到相同版本。原地編輯採用 BSD 版 `sed -i ''` 語法，在使用 GNU sed 的環境執行前須確認相容性。

### LIFF 地點設定頁

執行 `make update-liff-version` 時，`scripts/update_liff_version.sh` 依序改寫下列位置。

| 檔案 | 改寫內容 | 用途 |
| --- | --- | --- |
| `static/liff/location/index.html` | `style.css?v=…` 與 `app.js?v=…` | 讓讀到新版 HTML 的瀏覽器以新網址請求樣式表與程式碼。 |
| `static/liff/location/app.js` | `// AUTO_UPDATE_VERSION:` 後方、左括號前的文字 | 供維護者比對版本。註解本身不影響資源請求。 |

腳本只替換既有的雙引號資源引用與指定註解，不會補上遺失的 `?v=`，也不會修改 `style.css` 內容。結尾的 `grep -n` 會列出比對到的行。應確認兩個網址與註解的時間戳一致，並核對實際變更。頁面載入後的行為見 [LIFF 地點設定前端](../../user_interaction_and_line_integration/liff_location_settings_frontend.md)。

### 公告、使用說明與關於頁

`make update-static-version` 呼叫 `scripts/update_static_pages_version.sh`。腳本依序將 `static/announcements/index.html`、`static/help/index.html`、`static/about/index.html` 傳給 `update_file_version()`。目前儲存庫只有後兩個檔案，公告頁會觸發缺檔警告。

```mermaid
flowchart TD
    Start["取出下一個頁面路徑"] --> Exists{"檔案存在嗎？"}
    Exists -->|否| Skip["警告並略過"]
    Exists -->|是| Found{"檔案含有 cache-version 字串嗎？"}
    Found -->|是| Replace["依固定標籤格式替換 content 值"]
    Found -->|否| Insert["在符合格式的 UTF-8 字元集標籤後插入版本標記"]
    Skip --> More{"還有待處理的路徑嗎？"}
    Replace --> More
    Insert --> More
    More -->|有| Start
    More -->|無| Verify["列出摘要並顯示各現存檔案的第一筆比對結果"]
```

腳本預期的格式如下，時間戳為示例。

```html
<meta charset="UTF-8">
<meta name="cache-version" content="20261130-2341">
```

初步檢查只搜尋 `cache-version` 字串，替換時卻要求標籤格式吻合。若屬性順序、引號或空白改變，腳本可能顯示成功卻沒有改到檔案。摘要固定列出三個路徑，驗證區段也會重複輸出兩次。兩次輸出來自同一次更新，不能據此判定所有頁面都已更新。

**快取效果有差異。** LIFF 會變更資源網址。一般頁面只改寫 HTML 內的 `cache-version`，目前應用程式沒有讀取此標記來控制快取。它可供辨認回傳的頁面版本，但不會改變請求網址或 HTTP 快取標頭，也無法保證瀏覽器重新下載頁面。

## 部署與驗證

`app/main.py` 以 `StaticFiles(directory="static")` 掛載 `/static`。`docker-compose.dev.yml` 透過 `.:/code` 讓開發容器讀取工作目錄。`Dockerfile` 則以 `COPY . /code` 將靜態檔案納入映像。正式環境需要部署包含變更的映像，詳見[映像發布與基礎設施更新](release_and_publishing_automation_images.md)。

1. **核對本機差異。** 執行 `git diff -- static/`，逐檔檢查時間戳、原始內容與預期變更。兩支腳本都沒有檢查每次替換的命中次數。
2. **確認服務版本。** LIFF 腳本只印出 `make dev-up` 與 `make up` 提示。`docker-compose.prod.yml` 將 `app` 放在需明確啟用的設定檔中，單獨執行 `make up` 不會更新正式環境的應用程式。
3. **檢查瀏覽器收到的內容。** 先查看 `/static/liff/location/index.html` 回應內的版本，再比對網路請求中的兩個 `?v=`。若一般頁面仍顯示舊內容，檢查 `/static/help/index.html` 或 `/static/about/index.html` 的回應本文與快取標頭。若只有文件網站未更新，回到 Pages 作業核對部署的提交與網站成品。
