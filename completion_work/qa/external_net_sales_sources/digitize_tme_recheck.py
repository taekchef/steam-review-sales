#!/usr/bin/env python3
"""Independent deterministic recheck of an already locked image-derived case.

This is not an original Steam export, a new sales disclosure, or a proof that
the source sales timezone matches UTC. The original 561-copy locked target is
retained. The script records how the currently downloaded public PNG reproduces
the nominal integer bar readings, with its explicit pixel calibration.
"""
from pathlib import Path
import csv, datetime as dt, hashlib, json
import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parent
image_path = BASE / 'tme_daily.png'
im = np.asarray(Image.open(image_path).convert('RGB'))
assert im.shape == (1100, 1760, 3)
# Observed bar fill color. Annotation/text/discount shading are excluded.
mask = np.all(im == [231, 102, 36], axis=2)
xs = np.flatnonzero(mask.sum(axis=0) > 1)
groups = np.split(xs, np.where(np.diff(xs) > 1)[0] + 1)
groups = groups[:60]
assert len(groups) == 60
centers = np.array([(g[0] + g[-1])/2 for g in groups])
assert np.all((np.diff(centers) >= 14) & (np.diff(centers) <= 15))
# Visible y-grid: 0 at y=1011, 50 at 895, ..., 350 at 199.
# All first 60 days have visible nonzero bars; the no-gap center check above
# prevents treating later zero-sales omissions as consecutive dates.
baseline_y = 1011
pixels_per_unit = 116/50
launch = dt.date(2026, 8, 12)
rows = []
for i, group in enumerate(groups):
    top = int(np.where(mask[:, group].any(axis=1))[0][0])
    unrounded = (baseline_y - top) / pixels_per_unit
    rows.append({'calendar_day':i+1, 'date':str(launch+dt.timedelta(days=i)),
                 'bar_x_left':int(group[0]), 'bar_x_right':int(group[-1]),
                 'bar_y_top':top, 'unrounded_pixel_reading':unrounded,
                 'nominal_integer_net_units':round(unrounded)})
with (BASE/'tme_nominal_daily_recheck.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
result = {'source_image_url':'https://i.redd.it/vps68g96l54i1.png',
          'source_image_sha256':hashlib.sha256(image_path.read_bytes()).hexdigest(),
          'source_image_shape':list(im.shape), 'bar_rgb':[231,102,36],
          'baseline_y':baseline_y, 'pixels_per_unit':pixels_per_unit,
          'launch_calendar_date':str(launch),
          'C7':sum(r['nominal_integer_net_units'] for r in rows[:7]),
          'C60':sum(r['nominal_integer_net_units'] for r in rows),
          'day8_60':sum(r['nominal_integer_net_units'] for r in rows[7:60]),
          'old_space_target_reproduced':False,
          'source_declared_metric':'Steam copies sold per day (net)',
          'source_sales_timezone':'not stated',
          'exact_transaction_export':False,
          'calibration_is_deterministic_nominal_reading_not_statistical_CI':True,
          'caveat':'Integer reconstruction from developer image; source daily clock and refund posting convention remain unknown.'}
assert (result['C7'],result['C60'],result['day8_60']) == (779,1340,561)
result['old_space_target_reproduced']=True
(BASE/'tme_nominal_daily_recheck.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
