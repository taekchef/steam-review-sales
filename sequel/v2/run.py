"""Offline rebuild in this directory only. Optional raw price/order imports are separate."""
import os
import sys
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

def execute(file,*args):
    print("Running",file,*args,flush=True)
    subprocess.run([sys.executable,'-B',file,*args],cwd=HERE,check=True)

if __name__=='__main__':
    for key in ['MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:
        os.environ[key]='1'
    if '--check' in sys.argv:
        execute('../restore.py')
    else:
        execute('prepare.py', *(['--full'] if '--full' in sys.argv else []))
        for src in ['forecast/train','forecast/score','forecast/paired','pricing/value','pricing/mixture','comparison/peers','comparison/genres','comparison/editions',
                    'allocation/run','mechanisms/run','markets/run','report/demo']:
            execute(src+'.py')
    execute('mechanisms/verify.py')
    execute('allocation/audit.py')
    execute('verify.py')
