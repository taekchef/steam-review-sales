"""Download public source snapshots to memory only. Frozen results need no network."""

import hashlib
import os
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[v] = "1"
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "restored"


def prior(archive, suffix, **kw):
    z = ZipFile(next(BASE.glob(f"*{archive}*.zip")))
    files = [f for f in z.namelist() if f.endswith(suffix)]
    assert len(files) == 1, files
    return pd.read_csv(z.open(files[0]), compression="gzip" if suffix.endswith(".gz") else None, **kw)


def original(name, **kw):
    return prior("外部", "data/" + name + ".csv.gz", **kw)


SOURCES = {
    "ru": ("nitsaick/kaggle-predict-future-sales", "3f86a12e63b5dad68dc90b30f9ca41015e58674c"),
    "us": ("hbchoi0917/dbt-amazon-purchase-analytics", "e66ceb9e72de87a9ff03bad7230ffd22d62779fb"),
    "jp": ("Xzonn/FamitsuWeeklySales", "4d057f7a3b5e00a12d14f2a39184fd1504271813"),
}


def source(name):
    repo, revision = SOURCES[name]
    cache = HERE / f".{name}.zip"
    if cache.exists():
        z = ZipFile(cache)
    else:
        url = f"https://codeload.github.com/{repo}/zip/{revision}"
        with urlopen(url, timeout=120) as r:
            z = ZipFile(BytesIO(r.read()))
    assert z.comment.decode() == revision
    return z


def file_data(z, suffix, digest):
    contents = z.read(next(k for k in z.namelist() if k.endswith(suffix)))
    assert hashlib.sha256(contents).hexdigest() == digest
    return BytesIO(contents)


def save(df, file):
    path = HERE / file
    path.parent.mkdir(exist_ok=True)
    pd.DataFrame(df).to_csv(
        path,
        index=False,
        encoding="utf-8-sig",
        float_format="%.9g",
        lineterminator="\n",
        compression={"method": "gzip", "mtime": 0} if file.endswith(".gz") else None,
    )


def intervals(frame, groups):
    """Ratio of sums, clusters sampled as entire units."""
    m = frame.groupby(groups).sum()
    count = len(m)
    assert count > 1
    w = np.random.default_rng(1117).multinomial(count, np.repeat(1 / count, count), size=4000)
    a = w @ m.to_numpy()
    lo, hi = np.quantile(a[:, 1:] / a[:, [0]], [0.025, 0.975], axis=0)
    return dict(zip(frame.columns[1:], zip(lo, hi)))
