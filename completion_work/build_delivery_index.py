#!/usr/bin/env python3
"""Describe the completed artifacts after verified persistence receipts exist."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEST = HERE / 'deliverables'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--page-url', required=True)
    args = parser.parse_args()
    if not args.page_url.startswith('https://chatgpt.com/space/'):
        raise ValueError('Use the canonical result Page URL returned by Pages')
    data = read(DEST / 'verified_research_summary.json')
    numerical = read(HERE / 'qa/final_numerical_qa.json')
    replay = read(HERE / 'qa/offline_replay_qa.json')
    validation = read(DEST / 'packages/final_validation_package_receipt.json')
    if not (numerical.get('pass') is True or numerical.get('status') == 'PASS'):
        raise RuntimeError('Independent numerical QA has not passed')
    if replay.get('status') != 'PASS' or not validation.get('all_required_validation_passed'):
        raise RuntimeError('Final offline and visual validation must pass first')
    inventory = read(args.inventory)
    artifacts = []
    for item in inventory['artifacts']:
        p = Path(item['path'])
        if not p.is_absolute():
            p = ROOT / p
        if not item.get('persistence_confirmed'):
            raise RuntimeError('Unconfirmed artifact persistence: ' + str(p))
        digest = sha(p)
        if item.get('sha256') and digest != item['sha256']:
            raise RuntimeError('Artifact differs from persisted bytes: ' + str(p))
        if item.get('url') and not item['url'].startswith('https://chatgpt.com/'):
            raise ValueError('A delivery link must be a canonical ChatGPT HTTPS URL')
        artifacts.append({**item, 'path': str(p.relative_to(ROOT)),
                          'filename': p.name, 'bytes': p.stat().st_size, 'sha256': digest})
    manifest = {
        'delivery_date_Asia_Shanghai': '2026-12-09',
        'scope': 'Completed research supported by the acquired public historical data; no claim of complete Steam-market coverage or original exact daily sales milestones.',
        'result_page_url': args.page_url,
        'candidate_registry_games': 142633,
        'public_historical_frame_games': 15161,
        'primary_review_windows_completed': data['collection']['completed_games'],
        'main_analysis_eligible_games': data['main_experiment']['n_games'],
        'main_final_training_games': data['main_experiment']['train_n'],
        'main_test_games': data['main_experiment']['test_n'],
        'main_feature_observation_cross': data['feature_observation_cross'],
        'main_interval_target_is_independent_actual_units': False,
        'new_exact_day7_day60_estimate_pairs': 0,
        'independent_net_cases_evaluated': 3,
        'replay_csv_outputs_compared': replay['csv_outputs_total'],
        'replay_paired_jsons_compared': len(replay['paired_comparison_jsons_checked']),
        'independent_numerical_qa_passed': True,
        'all_final_document_pages_visually_reviewed': True,
        'native_powerpoint_opened': False,
        'artifacts': artifacts,
        'index_files_are_not_self_hashed': True,
    }
    (DEST / 'DELIVERY_MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    q = data['main_experiment']
    c = data['comparisons']['full']
    b = data['actual_main']['baseline']
    a = data['actual_main']['full']
    lines = [
        '# 公开数据研究交付与下载说明', '',
        f'**2026年12月9日｜[打开完整结果与附件]({args.page_url})**', '',
        '本轮已经完成已取得公开历史帧的采集、条件区间建模、独立实际收入辅助实验、三款净售外部案例、中文报告与可复算材料。全源目录保留142,633个编号，不设5,000款截断。', '',
        '## 主要结果', '',
        f'- 15,161个历史编号全部保留状态；14,958个首周窗口完成查询。严格主集合为{q["n_games"]:,}款，最终训练{q["train_n"]:,}款，时间外测试{q["test_n"]:,}款。',
        f'- 全特征减基准的区间NLL差为{c["interval_nll_difference"]:.8f}，发行月块95%区间为[{c["month_cluster_bootstrap95"][0]:.8f}, {c["month_cluster_bootstrap95"][1]:.8f}]。幅度很小，不能解释为真实销量误差已改善。',
        f'- 当前严格实际收入集合有{b["matched_complete_games"]}款、{b["test_games"]}次滚动预测；基准对数MAE为{b["log_mae"]:.6f}，全特征为{a["log_mae"]:.6f}。目标是第31—60日Steam毛收入。',
        '- 三款净售案例分别评价，不计算三款平均增益；原38款日度估计试点及旧收入快照原样保留。', '',
        '## 阅读与编辑材料', '',
        '结果页保存完整PDF、可编辑Word、Markdown源稿、可编辑PPTX、主游戏级CSV、字段字典和复现说明。PDF与Word来自同一正文；PPTX包含原生图表、嵌入数据、表格和讲稿提示。图表数值来自实际结果文件。', '',
        '| 文件 | 用途 | 大小MiB |', '| --- | --- | ---: |',
    ]
    for item in artifacts:
        if item.get('category') == 'package':
            continue
        link = f'[{item["filename"]}]({item["url"]})' if item.get('url') else item['filename']
        lines.append(f'| {link} | {item.get("description", "结果页附件")} | {item["bytes"]/1048576:.2f} |')
    lines += ['', '结果页附件由页面提供持久访问。下表的大型ZIP可直接下载；完整SHA-256和每项对应路径在DELIVERY_MANIFEST.json中。', '',
              '## 数据、代码与证据包', '',
              '| ZIP文件 | 范围 | 大小MiB | SHA-256前16位 |', '| --- | --- | ---: | --- |']
    for item in artifacts:
        if item.get('category') != 'package':
            continue
        if not item.get('url'):
            raise ValueError('Package download URL is required')
        lines.append(f'| [{item["filename"]}]({item["url"]}) | {item.get("description", "")} | {item["bytes"]/1048576:.2f} | {item["sha256"][:16]} |')
    lines += ['',
        '每个ZIP都是普通独立压缩包，不需要拼接。同一组存在多个编号时应全部取得，解压到同一个项目根目录。只重跑模型需全部replay_core；追溯原始月度来源、财报与评论响应还需全部source_evidence及review_evidence。final_validation保存最终文件的逐页图、独立核验和从交付核心包重新解压后的离线复算回执。', '',
        '## 离线复算', '',
        '使用Python 3.12及analysis/requirements.txt中的版本，在解压副本中执行，避免覆盖交付快照：', '',
        '```bash', 'export OPENBLAS_NUM_THREADS=1', 'export OMP_NUM_THREADS=1', 'export MKL_NUM_THREADS=1',
        'python completion_work/analysis/run_all_analyses.py --force', '```', '',
        '六组分析与图形入口会重新读取冻结数据，不重新联网采集。报告、Word与幻灯片的重建命令和环境依赖见RUN_ALL.md；已交付的Word与PPTX可直接打开编辑。Git bundle保存本轮真实提交历史，可离线clone，不伪造更早团队记录。', '',
        f'本轮实际解压核心包，在禁用Python互联网连接的副本中清除旧派生输出后重跑六组分析，比较{replay["csv_outputs_total"]}份结果CSV、{len(replay["paired_comparison_jsons_checked"])}份配对比较JSON以及两组收入摘要，数值验收通过。最终PDF、Word与PPTX全部页面均经过渲染检查；未声称在微软PowerPoint桌面程序中打开测试。', '',
        '## 使用边界', '',
        '主目标是月度第三方估计约束的第8—60日条件区间，不能取中点冒充实际销量。主集合允许没有负评等结构性未定义特征，原始缺失保留，填补只在模型训练中执行。14万目录、1.5万历史帧、1.1万主集合及两千余测试游戏是不同分母。', '',
        '原5,000款同窗口日度估计标签目标与另建100—300款独立实售目标仍需要新证据；本轮没有购买权限或假造标签。用户已确认以公开数据支持的研究完成本次交付。团队姓名、真实分工、人工复核和课程平台提交仍须据实际情况填写。', '',
    ]
    (DEST / 'DELIVERY_README_ZH.md').write_text('\n'.join(lines))
    print(json.dumps({'manifest': str(DEST / 'DELIVERY_MANIFEST.json'),
                      'readme': str(DEST / 'DELIVERY_README_ZH.md'),
                      'artifacts': len(artifacts)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
