# 新当前快照收入模型与 provider 补充情景：独立静态复核

复核时间：2026-12-09T03:08:30.146067+00:00。范围为代码及冻结输入表结构；未读取最终模型结果、第三批盲审标签，未运行新模型。

结论：**未发现新的阻断错误**。这是静态审查结论，最终结果仍需复算核验。

## current_verified11_scope

Fixed11 requires analysis_use_recommended, base_game_only, date_matches_review_window and official_launch_evidence_verified; current-complete primary additionally needs nonempty pain, valid median/short share and approval. Checked frozen15 input rows; 911/Thief not included.

## 911_handling

Added separately, model_launch_anchor_date used only for extra app. Remains disputed sensitivity only. Both 30d/60d taken from 2021H1; target_source_version_conflict propagated and prior 779000 disclosed in summary note.

## income_temporal_training

Each test uses rows with launch+60d < test launch+7d, min4 training games, fixed alpha1. This forbids own/future target windows; publisher report availability not claimed historical.

## preprocessing

Preprocess fitted separately on that test game training subset; no full cohort medians used.

## income_internal_comparison

Four feature specifications fit on same df and exact test games per scenario; accuracy computed on log1p truncated nonnegative dollar predictions.

## provider_protocol_rename

Target review_window_protocol_id renamed before counts merge; count protocol becomes review_window_protocol_id while target window_protocol_id remains separate. Three protocol values asserted. No suffix/name collision in frozen target header.

## provider_window_join

Counts/ng validate one-to-one on window_id+appid; pain aggregation keys include window_id+appid+window_start+window_end and merge uses all4. Start/end compared count-to-target. Same app cannot occur twice in a scenario or overlap main.

## provider_cutoffs

Uses main frozen val/test cuts and passes explicit provider right-bracket label availability to shared purge; debug partial main forbidden. No per-date performance selection.

## blank_text

nonempty_text requires string and strip-nonempty. Stable count includes blank bodies, encoded count excludes them; no blank body receives artificial zero pain. NaN pain share for zero usable bodies is train-imputed. Core dictionary source not edited.

## 解释边界与后续最终核验

- Static review is not final completed-run verification.
- Actual-income first60 end is a notional retrospective observation cutoff, not publisher report availability; not a live backtest.
- IID paired bootstrap conditions on fixed fitted models and this small selected cohort; no publisher clustering, refit, date or label uncertainty.
- 911 source values remain conflicting issuer disclosures and DLC/earlier-paid scope unresolved.
- If a scope has no >=4-training test game, current script will fail on empty prediction columns; this is fail-stop rather than silently emitting a valid result. Final cohort should be checked before interpretation.
- Provider analyses remain conditional date hypotheses and third-party estimated outcomes.

代码及输入 SHA-256 见同名 JSON；此前区间概率、整数区间、时间 purge、收敛检查见 independent_analysis_review.md，不用此次检查替换先前冻结凭据。
