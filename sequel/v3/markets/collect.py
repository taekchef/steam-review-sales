"""Optional source rebuild. run.py never needs network access or raw retail records."""

import os

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"
from pathlib import Path
import hashlib
from io import BytesIO
from urllib.request import urlopen
from zipfile import ZipFile
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parents[1]
OUT = ROOT / "frozen"
REV = "3f86a12e63b5dad68dc90b30f9ca41015e58674c"
URL = f"https://codeload.github.com/nitsaick/kaggle-predict-future-sales/zip/{REV}"
REF = BASE / "v2/markets/frozen/ru_pairs.csv.gz"
DATE0 = pd.Timestamp("2013-01-01")
CORE = ["strategy", "sim", "puzzle", "adventure"]
EXTRA = ["race", "sports", "music", "party", "education"]
# These products contain prominent action, combat or QTE mechanics. Retain for audit only.
MIXED = set(
    "aircon ilsturmovik divinity ufc wwe driver heavyrain trials patapon wipeout "
    "iceage valkyria monkeyball disneycars".split()
)
# Exclude racing products with combat or prominent arcade-action mechanics.
MIXED.update(["motorstorm", "splitsecond", "burnout", "sonickart", "benkart", "dreamkart", "lbp"])


def prior(name):
    with ZipFile(next((BASE / "restored").glob("*外部*.zip"))) as z:
        return pd.read_csv(z.open("data/" + name + ".csv.gz"), compression="gzip")


def freeze(df, name):
    df.to_csv(
        OUT / name,
        index=False,
        encoding="utf-8-sig",
        lineterminator="\n",
        float_format="%.12g",
        compression={"method": "gzip", "mtime": 0} if name.endswith(".gz") else None,
    )


def assignments():
    pubs = {}
    for line in (ROOT / "publishers.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        pub, *names = line.split()
        for n in names:
            assert n not in pubs
            pubs[n] = pub
    # Override with legacy publisher where series has a unique upstream label.
    old = prior("ru_registry")
    for ip, g in old.groupby("ip"):
        if g.group.nunique() == 1:
            pubs[ip] = g.group.iloc[0]
    rows = {}
    for r in old.itertuples():
        if r.style in CORE + EXTRA:
            ip = "rabbids" if r.item_id == 6100 else r.ip
            genre = "education" if ip in {"masha", "mashatales", "wonderpotter"} else r.style
            rows[r.item_id] = (ip, genre, r.wid, "base", "prior", r.group)
    for line in (ROOT / "codes.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        ip, genre, *works = line.split()
        for w in works:
            kind = {"+": "addon", "*": "pack", "~": "addon"}.get(w[0], "base")
            ids = []
            for block in w.split(":")[-1].strip("~+*!").split(","):
                a, *b = map(int, block.split("-"))
                ids.extend(range(a, (b or [a])[0] + 1))
            work = int(w[1:].split(":")[0]) if w.startswith("=") else ids[0]
            for i in ids:
                assert i not in rows and i not in old.item_id.values, i
                nm = f"unlinked_{i}" if w.startswith("!") else ip
                rows[i] = (nm, genre, i if w[0] in "!~" else work, kind, "review", pubs.get(ip, ""))
    df = pd.DataFrame.from_dict(
        rows, orient="index", columns=["ip", "genre", "work", "kind", "source", "publisher"]
    )
    df["scope"] = np.where(df.genre.isin(CORE), "core", "extended")
    df.loc[df.ip.isin(MIXED) | df.genre.eq("flight"), "scope"] = "mixed"
    df.loc[df.ip.isin(["aircon", "ilsturmovik"]), "genre"] = "flight"
    df.loc[df.ip == "mashatales", "genre"] = "education"
    df.loc[df.ip == "mashatales", "scope"] = "extended"
    assert df.groupby("work").ip.nunique().max() == 1
    assert df.groupby("work").kind.nunique().max() == 1
    assert df.groupby("ip").genre.nunique().max() == 1
    return df, old


def main():
    manual, old = assignments()
    cache = ROOT / ".ru.zip"
    z = ZipFile(cache if cache.exists() else BytesIO(urlopen(URL, timeout=180).read()))
    assert z.comment.decode() == REV

    def tab(file, digest):
        b = z.read(next(p for p in z.namelist() if p.endswith("/data/" + file + ".csv")))
        assert hashlib.sha256(b).hexdigest() == digest
        return pd.read_csv(BytesIO(b))

    x = tab("items", "4e606be321bd5f0e0d6dc35fe4c3eb15ded96eef6305cc6d7aa3187ee3b6a85d")
    p = tab("sales_train", "aa23f232a697beffc7764e06a3ede7007eba8c222ad7babbf61bd98841a65972")
    assert len(p) == 2935849
    x = x.rename(
        columns={"item_id": "sku", "item_name": "title", "item_category_id": "cat"}
    ).set_index("sku")
    x = x[x.cat.between(18, 31) & (x.cat != 25)].sort_index()
    assert len(x) == 3815 and manual.index.isin(x.index).all()
    x = x.join(manual)
    x["prior"] = x.index.isin(old.item_id).astype(int)
    x["scope"] = x.scope.fillna("outside")
    pairs = pd.read_csv(REF)
    x["v2ref"] = x.index.isin(pairs.ref).astype(int)
    assert len(set(pairs.ref) - set(old.item_id)) == 444
    p = p[p.item_id.isin(x.index)].rename(columns={"item_id": "sku"}).copy()
    p["day"] = (pd.to_datetime(p.date, format="%d.%m.%Y") - DATE0).dt.days
    assert p.item_cnt_day.eq(p.item_cnt_day.astype(int)).all()
    p["q"] = p.item_cnt_day.clip(lower=0).astype(int)
    p["returns"] = (-p.item_cnt_day).clip(lower=0).astype(int)
    p["rub"] = p.item_price.clip(lower=0) * p.q
    p["priced"] = p.q * (p.item_price > 0)
    p["row_type"] = x.scope.reindex(p.sku).to_numpy()
    p["idx"] = x.index.get_indexer(p.sku)
    mask = np.zeros((len(x), 1034), bool)
    mask[x.prior.eq(1), :] = True
    for i, t in pairs[["ref", "day"]].drop_duplicates().itertuples(index=False, name=None):
        mask[x.index.get_loc(i), t - 70 : t + (168 if t + 168 <= 1034 else 56)] = True
    p["covered"] = mask[p.idx, p.day]
    p["week"] = p.day // 7
    p["sale"] = p.q.gt(0)
    # Preserve full catalogue counts without distributing the original titles or transactions for excluded items.
    outside = x.scope == "outside"
    x.loc[outside, "title"] = ""
    x["sales_days"] = p[p.sale].groupby("sku").day.nunique().reindex(x.index, fill_value=0)
    x["units"] = p.groupby("sku").q.sum().reindex(x.index, fill_value=0)
    x["priced"] = p.groupby("sku").priced.sum().reindex(x.index, fill_value=0)
    x["returns"] = p.groupby("sku").returns.sum().reindex(x.index, fill_value=0)
    x["rub"] = p.groupby("sku").rub.sum().reindex(x.index, fill_value=0)
    p = p[p.row_type != "outside"].copy()
    a = p[p.sale].copy()
    a["receipt"] = 1
    a["net_day"] = a.day.mask(a.covered)
    a["net_q"] = a.q * (~a.covered)
    a["net_rub"] = a.rub * (~a.covered)
    a["net_priced"] = a.priced * (~a.covered)
    a["net_lines"] = (~a.covered).astype(int)
    frame = a.groupby(["sku", "week"]).agg(
        q=("q", "sum"),
        priced=("priced", "sum"),
        rub=("rub", "sum"),
        stores=("shop_id", "nunique"),
        sales_days=("day", "nunique"),
        lines=("receipt", "sum"),
        net_q=("net_q", "sum"),
        net_priced=("net_priced", "sum"),
        net_rub=("net_rub", "sum"),
        net_days=("net_day", "nunique"),
        net_lines=("net_lines", "sum"),
    )
    assert len(a[a.priced != a.q]) == 0
    frame = frame.join(
        p[p.returns.gt(0)].groupby(["sku", "week"]).returns.sum(), how="outer"
    ).fillna(0)
    x["first_day"] = a.groupby("sku").day.min()
    freeze(x.reset_index(), "catalog.csv.gz")
    freeze(frame.reset_index(), "weekly.csv.gz")
    e = prior("ru_events")
    e = e[e.event.isin(x.loc[~outside, "work"])].copy()
    e["in_v2pairs"] = e.event.isin(pairs.event).astype(int)
    e["in_v2cohort"] = e.event.isin(prior("cohort_RU").event).astype(int)
    freeze(e[["ip", "event", "anchor", "new", "kind", "in_v2pairs", "in_v2cohort"]], "dated.csv")
    print(
        x.groupby("scope").agg(skus=("cat", "size"), q=("units", "sum"), days=("sales_days", "sum"))
    )
    print(frame.sum())
    print("Dated", len(e))


if __name__ == "__main__":
    main()
