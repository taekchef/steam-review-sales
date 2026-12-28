"""Rebuild the original research tables in a disposable, version-local folder."""
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SEQUEL = HERE.parent
TMP = HERE / '.cache'

def run(cwd, script, *args):
    subprocess.run([sys.executable, '-B', script + '.py', *args], cwd=cwd, check=True)

def main(full):
    run(SEQUEL, 'restore', '--verify')
    run(SEQUEL, 'restore', '--all')
    TMP.mkdir(exist_ok=True)
    with ZipFile(SEQUEL/'restored/第11组-多市场研究复算包.zip') as z:
        z.extractall(TMP)
        base = TMP / '第11组-多市场研究复算包'
        if full:
            run(base,'run')
            tables = list((base/'results').glob('*.csv'))
            changed = [f.name for f in tables if f.read_bytes() != z.read(f.relative_to(TMP).as_posix())]
            print(f'{len(tables)} tables checked. Nonidentical:', changed)
            assert not changed and len(tables)==48
        else:
            for script in ['roster','observe']:
                run(base,script)
    with ZipFile(SEQUEL/'restored/第11组-外部训练与真实销量检验.zip') as z:
        z.extract('data/quotes.csv.gz',TMP)
    if full:
        with ZipFile(SEQUEL/'restored/第11组-数据和模型复算包.zip') as z:
            z.extractall(TMP)
        for test in ['verify_tables','score_audit']:
            run(TMP/'第11组-数据和模型复算包',test)
        s = subprocess.check_output([sys.executable,'-B','checks/check_broad.py'],cwd=SEQUEL)
        assert s.decode('utf8').splitlines() == (SEQUEL/'checks/broad-results.txt').read_text().splitlines()

if __name__=='__main__':
    main('--full' in sys.argv)
