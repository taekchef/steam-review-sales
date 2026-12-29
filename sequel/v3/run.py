"""Offline V3 reproduction. Defaults to training. Use --check for a read-only score audit."""
import argparse,os,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def run(script,*args):
    print('Running',script,*args,flush=True)
    subprocess.run([sys.executable,'-B',script,*args],cwd=ROOT,check=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true',help='Audit the shipped predictions without refitting')
    p.add_argument('--jobs',choices=[1,2,3,4],default=2,type=int,help='Parallel panel fits (default 2)')
    args=p.parse_args()
    for k in ('OMP_NUM_THREADS','NUMEXPR_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
    run('../restore.py','--verify')
    run('../v2/check_files.py')
    run('../restore.py','--all')
    if not args.check:
        run('policy/data.py')
        run('policy/features.py')
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            tasks=[pool.submit(run,'policy/fit.py',key) for key in ['peak','refresh','legacy','sales']]
            tasks.append(pool.submit(run,'policy/paired.py'))
            for t in tasks:t.result()
        for script in ['policy/evaluate','policy/bridge','policy/factor','policy/complement','policy/scale',
                       'drift/run','mechanisms/run','markets/run','usa/run','report/demo']:
            run(script+'.py')
    for script in ['policy/verify','drift/audit','mechanisms/verify','markets/verify','verify','report/check_charts']:
        run(script+'.py')
    print('Completed V3. The primary snapshot and V2 were read only.')
if __name__=='__main__':main()
