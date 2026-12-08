"""Conservative raster-reading intervals from Studio Ortica's 95-day Steam chart."""

import csv
import hashlib
from datetime import date, timedelta
from itertools import groupby
from math import ceil, floor
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parent
source = ROOT / 'loan-shark.png'
if hashlib.sha256(source.read_bytes()).hexdigest() != '84a0c991fe0a94dd5c6d436f5adace831e85d7e92f925655ee74b3bb475545c4':
    raise ValueError('Expected original 1414 × 558 source PNG')
image = np.asarray(Image.open(source).convert('RGB'))
assert image.shape == (558, 1414, 3)
blue = np.all(image == [43, 74, 99], axis=2)
refund = np.all(image == [164, 88, 76], axis=2)
background = np.all(image == [228, 223, 208], axis=2)
bar_x = blue[120:472, 99:1372].any(axis=0)
series = []
for has_bar, grouped in groupby(enumerate(bar_x), key=lambda item: item[1]):
    xs = [i + 99 for i, _ in grouped]
    if not has_bar:
        continue
    inside = slice(xs[0] + 2, xs[-1] - 1)
    top_blue = int(np.where(blue[100:473, inside].any(axis=1))[0][0]) + 100
    clear = refund[:top_blue, inside] | background[:top_blue, inside]
    clear_y = int(np.where(clear.any(axis=1))[0][-1])
    # Bracket the unseen top edge by the nearest unobstructed pixels and
    # allow an additional half-pixel on each side. The zero line is at y=472–473,
    # with the 3,500 line at y=119–121, hence 3,500 / (354 to 351) units per pixel.
    lower = max(0, floor((472 - (top_blue + 0.5)) * 3500 / 354))
    upper = ceil((473 - (clear_y - 0.5)) * 3500 / 351)
    index = len(series)
    series.append(dict(release_day=index+1, source_date=date(2025,8,8)+timedelta(days=index),
                       min_net_units=lower, max_net_units=upper))
assert len(series) == 95


def interval(rows):
    return sum(x['min_net_units'] for x in rows), sum(x['max_net_units'] for x in rows)


if __name__ == '__main__':
    for label,rows in [('day 1',series[:1]),('day 3',series[2:3]),('days 1–7',series[:7]),
                       ('days 1–8',series[:8]),('days 1–30',series[:30]),
                       ('days 8–60',series[7:60]),('all 95',series)]:
        print(label,interval(rows))
    # The image header reports 31,824 net units across these 95 bars. Use
    # that independent constraint to narrow the interval for the 53-day window.
    lo,hi=interval(series[7:60]);other_lo,other_hi=interval(series[:7]+series[60:]);
    print('days 8–60 with published 95-day total',max(lo,31824-other_hi),min(hi,31824-other_lo))
    for announced, subset in [(558,series[:1]),(3070,series[2:3]),(31824,series)]:
        lo,hi=interval(subset);assert lo <= announced <= hi
    with (ROOT/'loan_shark_chart_intervals.csv').open('w', newline='') as f:
        writer=csv.DictWriter(f, fieldnames=list(series[0]));writer.writeheader();writer.writerows(series)
