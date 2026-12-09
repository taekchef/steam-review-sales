# 缓存负评覆盖判据：限定范围静态复核

状态：**PASS_static_six_in_memory_cases**。本记录只证明代码审阅及六个内存反例/正例通过；**实际 44 个窗口的原始响应 QA 仍须由采集流程完成**，不能用本记录代替原始数据验收。

通过 AST 只读抽取 `retrieve_interval` 等三个函数，使用模拟响应，没有请求评论 API，也没有读取最终模型输出或最后一批痛点评审标签。

| 内存例子 | 预期覆盖完整 | 实际 |
|---|---|---|
| 后续页索引从 4 变成 5 | 否 | 否 |
| 后续页缺失索引 | 否 | 否 |
| 首页有正数计数但缺少 reviews | 否 | 否 |
| 合法缓存负评数与分段索引一致 | 是 | 是 |
| 总、正、负明确全为零，reviews 缺省 | 是 | 是 |
| HTTP 503，但正文外形合法 | 否 | 否 |

初版前三个反例曾被错误放行，现已要求全部已取页的 HTTP、评论数组结构和明确稳定索引有效。后续仅将结构与索引有效性拆成独立标志，因此记录时对同六个例子再核一次；没有扩大测试或数据范围。

独立原响应检查已包含缓存基线的全部原负评分页，并逐游标页核对 app、查询参数、窗口和索引。28 个六小时整数闭段无交叠、无漏秒；资格判断仍采用原整周末的编辑截止。只证明负评覆盖，不声称正评正文全收齐。

原 `audit_gap_raw_coverage.py` 现为调度器：先运行只收紧旧标志、保留前后快照的 `reconcile_gap_coverage_rules.py`，再运行不修改输入的 `audit_gap_raw_coverage_check.py`。本次未执行真实数据的调度或重算。

跨请求的计数一致仍不能证明原子同一时刻快照，必须保留回溯幸存评论和未观测成员/情感变化的限制。

## 记录时脚本 SHA256

- `completion_work/reviews/verify_index_gaps.py`：`c086a115389be559f47f7751d9ee9a080612812a826be6dc012f8b742e300cbd`
- `completion_work/reviews/audit_gap_raw_coverage.py`：`ab64cfd5779c3fcbfccdbd67a452869df741f3ee5b02d668aaf6f1a08435494f`
- `completion_work/reviews/audit_gap_raw_coverage_check.py`：`bc57d4e9bf601638ab1e02baad0f42154dd444663cbde7ed4e18d00adb5e4fef`
- `completion_work/reviews/reconcile_gap_coverage_rules.py`：`f7c6b08eece92194656939ad383d3965a63ec4baeac3397c2e2efb328e28bc43`
