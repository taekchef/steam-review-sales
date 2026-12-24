# 911 Operator：新增真实收入目标核验

可以新增第 16 款公开披露实际收入的记录，但存在**尚未解释的报告版本冲突**。对应 Steam app ID **503560**；PlayWay 2021 半年报第 23 页、5.3 节的“911”列报告上市 30 天累计 **817 千美元**、60 天累计 **982 千美元**。相减得该单报表口径下第 31–60 天 **165 千美元毛收入**。该记录仅加入范围、首发日期和来源版本有争议的敏感性研究，不直接加入原 9 款核心样本，不称为无争议真值。

## 报告版本冲突

[PlayWay 2020 年管理报告](https://www.playway.com/images/raporty/raporty%20roczne/2020%20-%20Sprawozdanie%20z%20dzia%C5%82alno%C5%9Bci%20PLAYWAY%20S.A.%20oraz%20GK%20PLAYWAY%20S.A.%20za%202020%20r.pdf) 于 **2021-04-30** 发布，第 20 页 §17.3 同一“911”列把 60 天收入列为 **779 千美元**，且没有 30 天总额。其 day1–5 数值与后来的半年报相同。原 PDF 页面渲染已确认 779 位于 911 列；30 天星号属于 Mr. Prepper 和 Tenants，不能用来解释 911 差异。

因此不能把早期 779 千美元与后期 817 千美元的 30 天值拼接，也不能从两版数值之间取平均。尚未找到发行方说明这是修订、DLC 范围调整还是错误。保留 `source_version_conflict=True`、`earlier_R60_usd=779000` 和两份来源；可运行的争议情景明确只使用 2021H1 同一报告中的 817/982 配对。

## 收入口径

[PlayWay 2021 半年报](https://www.playway.com/images/pdf/polroczny/SF2021Q2www/PlayWay_SSF%20IIq%202021%20end-sig-sig.pdf) 封面日期为 **2021-09-30**。第 23 页的该节明确平台 Steam、单位千美元、口径 gross；脚注说明后续结算还需扣除平台佣金、当地税项和退货。它不是净收入，也不是销量份数。165 千美元由两项已报告值相减得到；来源未声明舍入规则，不能把它声称为精确到美元的流水。

已保存原 PDF、页面文字和渲染图，并逐列视觉确认：60 天旁的星号属于 CMS21 的 48 天替代期，**不属于 911**；“含 2 DLC”位于其他列。911 列没有 DLC 脚注，但没有明确证明其收入完全排除了 DLC，因此 `base_game_only` 保持未知。

## Steam 日期与更早付费可玩冲突

[Steam 官方发行公告](https://store.steampowered.com/news/posts/?appids=503560&enddate=1491066765&feed=steam_community_announcements) 于 **2017-02-24** 宣布游戏可在 Steam 购买并发行 1.0。Steam 商店和[Games Operators 2020 招股书](https://www.gameops.pl/wp-content/uploads/2020/03/2020-03-03-Games-Operators-S.A._prospekt_do-publikacji.pdf) 第 83 页也给出 PC/Mac 发售日 2017-02-24。

同一官方公告记录了更早的 Kickstarter 付费档位 alpha、beta 和 2017-02-17 的预发行版本。因此 2017-02-24 可以作为**面向公众的 Steam 购买发行日**，不能升级为已核验的所有渠道首次付费可玩日。CSV 中 `first_paid_release_date` 留空，同时明确提供 `steam_public_paid_release_date` 与 `model_launch_anchor_date=2017-02-24`。

招股书第 83 页还列出 Special Resources 付费 DLC 同于 **2017-02-24** 发售，First Response 免费 DLC 于 **2017-03-24** 发售。这使本体收入范围的未知具有实质意义。

## 交付与使用方式

- `911_operator_actual_income_addition.csv`：一款一行，供模型合并；`strict_scope_compatible=False`、`eligible_for_income_core9=False`。
- `911_operator_income_verification.json`：完整字段、来源、PDF 哈希与口径说明。
- 首周窗口采用明确的公开 Steam 发行情景：2017-02-24 至 2017-03-02，UTC 日历 day1–7。
- 相应收入目标为 2017-03-26 至 2017-04-24 的 day31–60；这是财报窗口的日历解释，仍不等同原研究 day8–60 的净售份数。
- 原 `income15.csv` 未修改；补采评论由全量采集任务协调，不在本核验脚本中请求评论接口。

源文件 SHA-256：

- PlayWay 2021 PDF：`4661fddc6cd114ca2668271ff0c9dcbd15ae37daf908ae26534510d618e7ff14`
- Games Operators 招股书：`3db5b9573a3a961362806294462952eafac99a53e9e82b88cc447f52ddfc956f`
- Steam 发行公告原 HTML：`970cf1c41a711c860fa2057b6f3161d53c590477e5ad496c70c405970ca456a2`

此核验支持增加实际披露记录，不支持扩大为一个没有口径争议的核心样本，也不增加任何独立实际销量份数标签。
