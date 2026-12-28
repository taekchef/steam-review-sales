"""Verify V2 deliverables, scripts and tables without network or third-party packages."""
from hashlib import sha256
from pathlib import Path
root=Path(__file__).resolve().parent
entries=(root/'V2SUMS.sha256').read_text(encoding='utf-8').splitlines()
bad=[]
for line in entries:
    digest,name=line.split('  ',1)
    path=root/name
    if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
        bad.append(name)
if bad:
    raise SystemExit('Missing or modified files: '+', '.join(bad))
print('Verified',len(entries),'V2 files.')
