"""Build the teammate handoff with stable member names and timestamps."""
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
pack=root/'第11组-队友交接包V3.zip'
files=sorted(x for x in (root/'delivery').iterdir() if x.is_file() and not x.name.startswith(('.','~')))
with ZipFile(pack,'w',compression=ZIP_DEFLATED) as z:
    for x in files:
        member=ZipInfo(pack.stem+'/'+x.name,date_time=(2026,12,28,0,0,0))
        member.external_attr=0o100644 << 16
        z.writestr(member,x.read_bytes(),compress_type=ZIP_DEFLATED)
with ZipFile(pack) as z:
    assert z.testzip() is None and all(z.read(pack.stem+'/'+x.name)==x.read_bytes() for x in files)
print('Packed and verified',len(files),'files.')
