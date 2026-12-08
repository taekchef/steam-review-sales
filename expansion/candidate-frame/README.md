# Steam 长尾销量研究的扩样清单

截至 2026 年 12 月 8 日，本轮从 627 款带有公开销量线索的游戏入手。9 款与首轮 38 款重合，618 款是新增候选。先前找到的两个样本外案例也在原 38 款之外，且均未出现在这一索引中。三份名单按 Steam 游戏编号取并集，共 658 款。并集反映已考虑的范围；有效销量标签仍按原题逐项审核。

## 已核对的数字

| 项目 | 结果 |
| --- | --- |
| The Game Census 索引 | 627 个不同游戏编号，每个编号有一条销量记录及其参考链接。153 款被索引标记为仅 PC。 |
| 用索引自带的发售日初筛 | 142 款的披露日期落在前 60 天，其中 65 款标为仅 PC。3 条命中名义第 7 天，1 条命中名义第 60 天。 |
| 查询 Steam 发售元数据 | 627 款均得到官方接口结果。626 款取得可用于初筛的发售日期，其中 2 款需补用商店列出的抢先体验首发日。 |
| 首周评论核查 | 核查上述 65 款及其他平台栏中恰逢任一端点的 3 款，共 68 款。它们均来自新增候选。 |
| 逐款核查商店日期 | 68 款中有 27 款的 Steam 商店单列了抢先体验发布日期，14 款的披露相对日与索引初筛不同。原 68 款中有 59 款的披露仍在校正后的前 60 天内，9 款移到第 60 天以后。 |
| 能获得的购买评论 | 68/68 款都有可见的首周 Steam 购买评价。首周按 UTC 日历计算，按游戏分别为 4 至 55,880 条，合计 298,185 条。当前显示 259,259 条推荐、38,926 条不推荐。 |

68 款的核查资格在读取评论数量或好评率前根据索引定义。网站将有公开销量披露的游戏纳入索引，公开披露意愿、销量规模和平台构成均会影响覆盖。这里的 68/68 只回答本轮选中项目能否取到评论汇总。首发当时的好评率还需逐条核实最后编辑时间，首周时长和文本特征也需另行提取。

## 数据和复算

- 用于继续找销量的表为 [627 款候选清单](candidate_registry.csv)。其中保留原样本标记、先前已有证据、索引预计日期、Steam 元数据和指向原始披露的链接。优先组有额外的商店页面核查。
- 用于判断评论可达性的表为 [68 款首周购买评论计数](priority_firstweek_review_counts.csv)。日期和渠道已实际筛选，错误与缺失单独记录，未下载评论正文或玩家身份信息。
- [4 条端点线索复核](endpoint_source_checks.csv) 记录了制作人原文、发行方公告或同期报道、平台范围和适用边界。比如 Far Far West 公告给出 Steam 首个周末超过 50 万份，Sledding Game 的作者写明 5 天达到 10 万份。索引日期与目标日期重合，仍须核对原文的统计期、渠道、退款和第二端点。
- [The Game Census 的原始快照](source/game_census_2026-12-08.csv) 保留完整引用信息。另附 [首轮编号与先前案例](source/known_games.csv)、[官方查询快照](source/steam_lookup.json) 和 [生成代码](expand_candidates.py)。快照只含游戏级汇总。

在 Python 3.12 环境中运行以下命令，即可从随附快照离线重建两张主要表格。附加 `--refresh` 可重新查询 Steam，刷新后可见评论和日期元数据可能变化。

```sh
python3 -m pip install -r requirements.txt
python3 expand_candidates.py
```

## 字段与使用边界

1. 索引的 `indexed_milestone_units` 是 Wikidata 经索引整理的销量陈述；`indexed_milestone_date` 为索引对应日期。`indexed_pc_only` 仅表示索引在 IGDB 平台栏里看到 PC、Mac 或 Linux。Steam 平台、售出或出货、是否扣退款和数据截至何时均要看原文。
2. 研究按发售当天第 1 天计算。筛查先取 Steam 专属原始发售时间和当前发售时间中较早的 UTC 日期。优先组另外查询官方商店显示的抢先体验日期。若其显著早于官方接口列出的日期，用商店所示日历日筛查，并保留日期来源。两个例子分别是 WARNO（商店的抢先体验日期为 2022-01-20）及 shapez 2（2024-08-15）。两者的当前商店发售日均晚于抢先体验。未逐个查阅优先组以外的 559 个商店页面。AppID 45760 的商店接口没有有效的 Steam 发售时间，当前同名商店与较早的系列版本公告对应不同起点，该项留待核对。[WARNO 商店](https://store.steampowered.com/app/1611600/) · [shapez 2 商店](https://store.steampowered.com/app/2162800/) · [Ultra Street Fighter IV 商店](https://store.steampowered.com/app/45760/)
3. 首周查询调用官方 `IUserReviewsService/GetAppReviews`，取 `languages=["all"]`、`purchase_type=0`、`review_type=0`，保留默认题外评论过滤。日期指从首发日 UTC 零时至第 7 天 UTC 23:59:59。只取一条样例验证窗口和购买标志，合计取自服务器 `total_matching`，并核对好评与差评之和、`total_reviews` 三者一致。`current_positive` 与 `current_negative` 是**查询日仍可见的评价状态**。研究上真正可追溯的首周评价要进一步筛选最后编辑时间；同一账户的跨游戏行为没有合并。[Steam 官方参数说明](https://partner.steamgames.com/doc/webapi/IUserReviewsService)
4. `census_window_outcome` 记录此单项索引对第 8–60 天销量窗口的验证状态。`previous_window_evidence` 单独保留此前由其他来源取得的证据。模型训练应从逐款核验表选取口径相符的结果，候选索引可用于查找证据与部署采集优先级。上线不足 60 个完整日历日的游戏有单独标记。

### 来源

候选销量索引来自 The Game Census (thegamecensus.com)，根据 CC BY 4.0 使用。此处保留原始快照，并衍生了与研究名单的交集、相对发售日及筛查状态。快照的 SHA-256 为 `f1d6843dcbea7a7bb35e354694b7c1b1dcb9c0eb7cd4cefea4eb66f7cf4e8458`。[索引下载与字段解释](https://thegamecensus.com/data) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
