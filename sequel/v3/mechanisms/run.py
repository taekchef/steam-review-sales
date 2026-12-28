"""Recompute mechanism tests from the frozen study archive and two price panels."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS',
          'VECLIB_MAXIMUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[k]='1'

from data import Data
import benchmark
import channels
import timing
import twins
import versions
import adjacent


def main():
    data=Data()
    timing.run(data)
    twins.run(data)
    versions.run(data)
    pred=benchmark.train(data)
    channels.run(data,pred)
    adjacent.run(data,pred)
    from verify import check
    check()


if __name__=='__main__':
    main()
