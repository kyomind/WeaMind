# 天氣地圖選單入口上線與 v1.5.0 發布

整理日期：2026-12-25

## MEMOS

六宮格右下角已從「更多資訊」正式切換為「天氣地圖」（`https://k8s.kyomind.tw/map/?openExternalBrowser=1`），Kyo 已於實機 LINE 驗證上線生效。後端已移除退場的 `OtherMenuAction` 與 `UriChoice`/`UriChoicesRecipe`，並發布 `v1.5.0`、合併 `weamind-infra` #32 交由 GitOps 部署。無未結待辦。

## 變更與取捨

- **相關 Issues**：父票 [#157](https://github.com/kyomind/WeaMind/issues/157)，子票 [#158](https://github.com/kyomind/WeaMind/issues/158)（選單設定、圖片與文件，合併 `c769dac`）、[#159](https://github.com/kyomind/WeaMind/issues/159)（LINE 全體切換）、[#160](https://github.com/kyomind/WeaMind/issues/160)（移除後端舊程式，合併 `d389efb`），均已關閉。
- **外部瀏覽器開啟**：採用 `?openExternalBrowser=1`，讓手機 LINE 跳外部瀏覽器開啟，與 Safari／Chrome 及主畫面共用 `localStorage` 的釘選地點。
- **ADR 0001 範圍調整**：[0001-separate-web-repo-same-host.md](adr/0001-separate-web-repo-same-host.md) 已更新，記錄 `k8s.kyomind.tw/map/` 由全體預設選單對外開放，仍暫緩自訂 `weather.kyomind.tw` 網域（接受日後換網域需重新釘選）。
- **圖片匯出工具**：以 macOS `sips` 由 `docs/rich_menu/rich_menu_template.svg` 匯出 `2500×1686` PNG（`893,082 bytes`），避免無頭 Chrome 合成粗體與字距位移影響其餘 5 格。
- **刻意保留**：`static/about/` 與 `static/help/` 保留不動，避免外部書籤 404。`README.md` 原本引用的外部舊截圖已改為直接引用 repo 內的 `docs/rich_menu/rich_menu.png`，避免日後再次不同步。

## LINE 正式選單與回復

| 用途 | Rich Menu ID |
| --- | --- |
| 新正式預設 | `richmenu-292fed2baf5c203e068b148f0715713f` |
| 舊預設（保留供回復） | `richmenu-9fecb5cb6bd44c84249eea2993ac97d0` |

新舊選單均留在 LINE 平台。切換前已讀回 LINE API 確認遠端 JSON 與本地 `docs/rich_menu/rich_menu_config.json` 一致、遠端 PNG 與本地 `docs/rich_menu/rich_menu.png` 位元組及 SHA-256（`13add6af73fc9b9d...`）一致；切換後讀回 `GET /v2/bot/user/all/richmenu` 確認生效。

需要回復時（需帶 `BASE_URL=https://k8s.kyomind.tw`，因本機 `.env` 未設定該欄），確認授權後執行：

```sh
BASE_URL=https://k8s.kyomind.tw uv run python - <<'PY'
from scripts.rich_menu_manager import set_default_rich_menu

if not set_default_rich_menu('richmenu-9fecb5cb6bd44c84249eea2993ac97d0'):
    raise SystemExit('Rollback request failed; inspect LINE state before retrying')
PY
```

操作後須讀取 `GET /v2/bot/user/all/richmenu` 確認實際預設。

## v1.5.0 發布與部署狀態

- **Release**：[v1.5.0](https://github.com/kyomind/WeaMind/releases/tag/v1.5.0)（CHANGELOG commit `57e06ac`、版本 commit `8f425b5`、annotated tag `v1.5.0`）。
- **本機驗證**：合併後 `main` 通過 `uv run pytest`（364 passed）、`uv run ruff check .`、`uv run ruff format --check .`、`uv run pyright .`（0 errors）。
- **遠端驗證**：CI（`51791423802`）、CodeQL（`51791423840`）、Auto Release（`51791423444`）、Publish Release to GHCR（`51791423397`）皆通過。
- **K8s 部署**：[weamind-infra #32](https://github.com/kyomind/weamind-infra/pull/32)（`1d4828d`，`ghcr.io/kyomind/weamind:1.4.0` → `1.5.0`）已於 CI `Validate` 通過後合併，由 GitOps 自動同步部署；未另外直接查詢 K8s Pod 滾動結果。
