"""Offline analysis of historical out-of-sample scores. From v3 run python -B drift/run.py."""
import os
for var in ('MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ[var] = '1'

import audit
import candidates
import compare
import composition
import data
import interactions


def main():
    frozen, panels = data.build()
    compare.main(panels)
    candidates.main(frozen, panels)
    composition.main(panels)
    interactions.main(frozen, panels)
    audit.main()
    scores = audit.read('contrasts.csv')
    columns = ['sample', 'n_early', 'n_recent', 'early', 'recent', 'change', 'pub_change_lo', 'pub_change_hi']
    print(scores.loc[scores.metric.eq('gain'),columns].round(5).to_string(index=False))


if __name__ == '__main__':
    main()
