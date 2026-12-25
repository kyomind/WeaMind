# 網頁前端獨立成 repo，但與 API 共用網域

WeaMind 要新增天氣地圖網頁，作為 LINE Bot 以外的入口。前端放在獨立的 private repo `weamind-web`，天氣 API 留在 WeaMind。兩者部署在同一個 K8s 叢集，由 Ingress 把 `k8s.kyomind.tw/map` 分流到前端，其餘路徑照舊送到 WeaMind。這樣前端可以單獨發版，不必滾動更新 Bot，Node 建置流程也不會進入 WeaMind；共用網域則可沿用現有憑證，且不需處理 CORS。

## Considered Options

- **前端放在 WeaMind 的 `static/`**：不用新增 K8s 資源，部署最省事，LIFF 頁面也是這樣做；但只改前端也要發版並更新 Bot 的 Pod。
- **前端放在靜態網站代管（例如 Cloudflare Pages）**：前端更新最快，但不走現有的 K8s 部署流程，API 也要處理跨網域。
- **一開始就用 `weather.kyomind.tw`**：網址較好記，但要先設定 DNS、憑證和 Ingress。第一版只給 Kyo 自己用，先不做；開放給所有 Bot 使用者後仍維持暫緩（見下方更新）。

## Consequences

- `weamind-infra` 要多維護一組前端的 Deployment、Service、Ingress 規則和映像版本更新流程。
- 原始碼雖是 private，映像會公開，因此映像只能放建置後的網頁檔，不能含原始碼或機密。
- API 與前端分開發版，修改 API 回應格式時要顧及線上的前端版本。
- 釘選地點存在瀏覽器並綁定網域，日後換網域要重新釘選，也要重新加入手機主畫面。

## 更新（2026-12-25）：開放給所有 LINE Bot 使用者

`k8s.kyomind.tw/map/` 不再只給 Kyo 自己用，改由預設 Rich Menu 的「天氣地圖」按鈕開放給所有 LINE Bot 使用者。`weather.kyomind.tw` 仍然暫緩；代價是日後若換網域，受影響的會是所有使用者，他們都要重新釘選地點，也要重新加入手機主畫面。
