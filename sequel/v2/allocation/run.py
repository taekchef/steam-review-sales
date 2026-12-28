"""Rebuild all results from the frozen snapshot and v2 US price history."""
import os
for key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS']:
    os.environ[key] = '1'

import fit
import score
import periods
import turnover
import audit


if __name__ == '__main__':
    fit.main()
    score.main()
    periods.main()
    turnover.main()
    audit.main()
