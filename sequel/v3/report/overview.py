"""Render the repository figure from the restored monthly panel and paired test results."""
from check_charts import ROOT, monthly_gaps, np, pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

INK = '#142F45'
SUBTLE = '#4C6174'
GRID = '#DCE5EB'
TEAL = '#00756E'
RUST = '#B34A23'
OUTCOMES = [('online', '月均在线人数', TEAL, 'o'), ('sales', '估算销量', RUST, 's')]


def results():
    table = pd.read_csv(ROOT / 'policy/paired.csv')
    paired = table.query("history == 'history' and with_series == 'family'")
    paired = paired.set_index('period').loc[['all', 'early', 'late']]
    assert list(paired.blocks) == [287, 129, 158]
    for key, *_ in OUTCOMES:
        np.testing.assert_allclose(paired[key], (paired[key + '1'] - paired[key + '0']) / paired.blocks)
    return paired, monthly_gaps()


def overview():
    paired, gaps = results()
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['Noto Sans CJK SC', 'Noto Sans CJK JP', 'Microsoft YaHei', 'PingFang SC', 'DejaVu Sans'],
        'font.size': 13, 'text.color': INK, 'axes.labelcolor': SUBTLE,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.spines.bottom': False, 'axes.spines.left': False,
        'xtick.color': SUBTLE, 'ytick.color': SUBTLE,
        'xtick.major.size': 0, 'ytick.major.size': 0,
    })
    fig = plt.figure(figsize=(13.8, 5.5), facecolor='white')
    left = fig.add_axes([.064, .207, .405, .565])
    right = fig.add_axes([.643, .207, .305, .565])
    for x, title, detail in [
        (.035, 'A    上架前后各月的旧作增长概率差', '同系列旧作与同厂对照之差，单位为百分点'),
        (.535, 'B    加入系列信息后的样本外预测增益', '首选命中率变化及 95% 置信区间，单位为百分点'),
    ]:
        fig.text(x, .91, title, fontsize=17.5, weight='bold')
        fig.text(x, .843, detail, fontsize=13.3, color=SUBTLE)
    fig.add_artist(Line2D([.5, .5], [.16, .934], color=GRID, linewidth=1.1, transform=fig.transFigure))
    months = np.arange(-1, 13)
    left.set(xlim=(-1.65, 12.5), ylim=(-13.5, 26.5), yticks=[-10, 0, 10, 20])
    left.set_xticks([-1, 0, 2, 4, 6, 8, 10, 12], ['−1', '上架', '+2', '+4', '+6', '+8', '+10', '+12'])
    left.tick_params(pad=6)
    left.grid(axis='y', color=GRID, lw=.9)
    left.axhline(0, color='#8C9DA9', lw=1.1)
    left.axvline(0, color='#8C9DA9', lw=1.1, linestyle=(0, (3, 3)))
    for j, (_, _, color, shape) in enumerate(OUTCOMES):
        left.plot(months, gaps[j], color=color, marker=shape, ms=6.5 if j == 0 else 7.6,
                  markeredgecolor='white', markeredgewidth=.8, lw=2.5, zorder=4-j)
        left.annotate(f'{gaps[j, 1]:+.2f}', xy=(0, gaps[j, 1]),
                      xytext=(10, 1) if j == 0 else (-8, -9), textcoords='offset points',
                      ha='left' if j == 0 else 'right',
                      va='bottom', weight='bold', color=color, fontsize=14)
    right.set(xlim=(-4, 16), ylim=(-.48, 2.48), xticks=[-4, 0, 4, 8, 12, 16], yticks=[])
    right.tick_params(pad=6)
    right.grid(axis='x', lw=.9, color=GRID)
    right.axvline(0, color='#8094A1', lw=1.3)
    for y in [.5, 1.5]:
        right.axhline(y, color=GRID, lw=.9)
    for i, (period, row) in enumerate(paired.iterrows()):
        y = 2 - i
        label = {'all': '全部样本', 'early': '2017–2020', 'late': '2021–2024'}[period]
        right.text(-.045, y+.12, label, transform=right.get_yaxis_transform(), ha='right',
                   va='center', weight='bold' if not i else 'normal', fontsize=13)
        right.text(-.045, y-.14, f'{int(row.blocks)} 组', transform=right.get_yaxis_transform(),
                   ha='right', va='center', fontsize=12.4, color=SUBTLE)
        for j, (key, _, color, shape) in enumerate(OUTCOMES):
            v, lo, hi = (100 * row[key + suffix] for suffix in ('', '_lo', '_hi'))
            h = y + (.166 if j == 0 else -.166)
            right.errorbar(v, h, xerr=[[v-lo], [hi-v]], color=color, marker=shape,
                           ms=8.5, capsize=4.5, elinewidth=2.1, capthick=1.6, zorder=3)
            right.text(hi+.65, h, f'{v:+.2f}' if v else '0.00', color=color, va='center',
                       fontweight='bold', fontsize=13.4)
    handles = [Line2D([], [], color=c, lw=2.5, marker=m, ms=8, label=label)
               for _, label, c, m in OUTCOMES]
    fig.legend(handles=handles, ncol=2, loc='center', bbox_to_anchor=(.5, .063),
               columnspacing=2.8, frameon=False, fontsize=13.8)
    target = ROOT / 'report/preview/overview.png'
    fig.savefig(target, dpi=175)
    plt.close(fig)


if __name__ == '__main__':
    overview()
