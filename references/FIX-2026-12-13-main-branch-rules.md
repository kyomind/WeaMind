# WeaMind 預設分支保護決策

整理日期：2026-12-13

## MEMOS

Kyo 已決定允許一般 push 到 main。本文件是 WeaMind 分支保護的決策主檔。除非 Kyo 主動要求重新評估，後續 AI 在安全審計、排程維護或 CI 調整時，請勿再建議或啟用強制 PR、必過狀態檢查或合併前必須跟上 main 的規則。

GitHub 設定已還原並驗證生效，規則沒有待辦。下次例行同步可從主力機的 ~/Library/Logs/cronjobs/sync-repos.log 確認 WeaMind 推送結果。

## 原因與適用範圍

2026-12-06 處理 [agent-scheduler #11](https://github.com/kyomind/agent-scheduler/issues/11) 時，為限制使用 owner 權限的自動維護合併，將 PR 和兩項 CI 檢查設為整個預設分支的必要條件。這也擋住文件直推，以及 update-repo-skills 在本機提交後由 sync-repos.sh 每小時推送的流程。12 月 11、12 日兩筆 skills 更新因此卡在本機，cron 收到 GH013。

新功能和修錯仍依 AGENTS.md 使用功能分支。保留現有 CI 工作流程。若要限制無人值守的合併，優先在維護 Job 內檢查 CI 結果。允許直接推送代表變更可能在 CI 完成前就進入 main。

## 還原與驗證

2026-12-13 已將 [basic 規則集](https://github.com/kyomind/WeaMind/rules/6085414) 還原為僅禁止刪除及強制推送。規則集維持 active，適用預設分支，無例外帳號。以 gh api repos/kyomind/WeaMind/rules/branches/main 回讀，僅有 deletion 與 non_fast_forward。當下尚未觀測到 3c93972、d72de2a 推送成功。
