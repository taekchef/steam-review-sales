"""Reproduce the broad-market follow-up from frozen estimates and saved predictions."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import argparse
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def member(z, suffix):
    names = [p for p in z.namelist() if p.endswith(suffix)]
    if len(names) != 1:
        raise ValueError((suffix, names))
    return BytesIO(z.read(names[0]))


def read(z, suffix):
    return pd.read_csv(member(z, suffix), low_memory=False,
                       compression="gzip" if suffix.endswith(".gz") else None)


def breadth(raw):
    g = raw.loc[raw.rel.isin(["registry", "title_company"]) &
                raw.s_base.gt(0) & raw.s_post.notna()].copy()
    g["rise"] = g.s_post > g.s_base + 1e-7
    g["fall"] = g.s_post < g.s_base - 1e-7
    r = g.groupby("launch").agg(count=("old", "size"), start=("s_base", "sum"),
                               end=("s_post", "sum"), up=("rise", "any"), down=("fall", "any"))
    growing = r.end > r.start + 1e-7
    mixed = r.up & r.down
    print("销售估计面板（上架数、配对数、发行商标签、旧作合计增长）",
          len(r), len(g), g.publisher.nunique(), growing.sum())
    print("多款旧作、涨跌并存、其中合计上升、合计下滑",
          (r["count"] > 1).sum(), mixed.sum(), (growing & mixed).sum(),
          ((r.end < r.start - 1e-7) & mixed).sum())
    assert (len(r), len(g), g.publisher.nunique(), growing.sum(), mixed.sum()) == (1380, 2707, 622, 527, 236)


def mixed_control(peer):
    v = peer[(peer.measure == "s") & (peer.match == "same_publisher")].copy()
    print("估算销量可配对上架、发行商月份", v.launch.nunique(), v.block.nunique())
    # Among old games sharing a control, retain the closest match using historical distance.
    u = v.sort_values("dist").drop_duplicates(["launch", "other"])
    assert not u.duplicated(["launch", "old"]).any()
    n = u.groupby("launch").size()
    print("涨跌双边门槛、可比上架、同系列混合、对照混合、仅同系列混合、仅对照混合")
    for threshold in [0, .1, .2, .3]:
        out = pd.DataFrame(index=n[n >= 2].index)
        for s in ("own", "peer"):
            ratio = u[s+"_post"] / u[s+"_base"] - 1
            by_launch = ratio.groupby(u.launch)
            out[s] = (by_launch.max() > threshold + 1e-7) & (by_launch.min() < -threshold - 1e-7)
        print(threshold, len(out), out.own.sum(), out.peer.sum(),
              (out.own & ~out.peer).sum(), (~out.own & out.peer).sum())
        if threshold == 0:
            assert (len(out), out.own.sum(), out.peer.sum()) == (244, 111, 111)


def cross_section(j, games, md):
    genres = j.launch.map(games.genres).fillna("").str.split("|", regex=False)
    story = md.tags.fillna("").str.split("|", regex=False).map(lambda tags: "Story Rich" in tags)
    both = j.launch.map(story).eq(True) & j.old.map(story).eq(True)
    for m in ("a", "s"):
        j[m] = ((j[m+"_open"] > j[m+"_base"]+1e-7).astype(float)
                - (j["ref_"+m+"_open"] > j["ref_"+m+"_base"]+1e-7).astype(float))
    samples = [("全部", j), ("2021年前", j[j.month < "2021-01"]),
               ("2021年起", j[j.month >= "2021-01"]),
               ("剔除配对最多的五家", j[~j.publisher.isin(j.publisher.value_counts().head(5).index)]),
               ("去重对照", j.sort_values("distance").drop_duplicates(["block", "peer"])),
               ("新旧均为Story Rich", j[both])]
    for name in ["Action", "Adventure", "RPG", "Strategy", "Simulation", "Sports", "Racing", "Casual", "Indie"]:
        samples.append((name, j[genres.map(lambda x: name in x)]))
    print("上架月分组、配对数、上架数、发行商月份、发行商数、在线增长概率差、估销量增长概率差（百分点）")
    for name, data in samples:
        k = data.groupby("block")[["a", "s"]].mean()
        values = (k.mean()*100).round(2).tolist()
        print(name, len(data), data.launch.nunique(), len(k), data.publisher.nunique(), *values)
        if name == "全部":
            assert (len(data),len(k),data.publisher.nunique()) == (959,358,95)
            assert values == [22.31, 2.39]
        if name == "新旧均为Story Rich":
            assert (data.launch.nunique(),len(k)) == (110,103)
            assert values == [24.21, -4.78]


def prediction(p):
    # Same candidate games, same held-out publisher-month. Ties receive fractional credit.
    p["plain"] = (p.history + p.tree_history) / 2
    print("集成模型、时期、发行商月份、无系列信息命中、加入系列信息命中")
    for task in ["a_open", "s_open"]:
        pv = p[p.task == task]
        for label, w in [("全部", pv), ("2021年前", pv[pv.date < "2021-01"]),
                         ("2021年起", pv[pv.date >= "2021-01"])]:
            counts = []
            for k in ["plain", "blend"]:
                use = w[w[k] >= w.groupby("block")[k].transform("max") - 1e-10]
                counts.append(use.groupby("block").actual.mean().sum())
            print(task, label, w.block.nunique(), *counts)
            if label == "全部":
                assert w.block.nunique() == 295
                assert counts == ([154,181] if task == "a_open" else [157,157])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "restored")
    folder = parser.parse_args().input
    print("数据来源为已归档的估算销量、在线人数与样本外预测。本次核验不重训。")
    with ZipFile(folder / "第11组-数据和模型复算包.zip") as z:
        with ZipFile(member(z, "第11组-用途替代与销量-复算包.zip")) as inner:
            metadata = read(inner, "data/metadata.csv.gz").drop_duplicates("steamId").set_index("steamId")
    with ZipFile(folder / "第11组-多市场研究复算包.zip") as z:
        breadth(read(z, "results/named_events.csv"))
        mixed_control(read(z, "results/peer_list.csv"))
        cross_section(read(z, "results/joint_matches.csv"),
                      read(z, "data/games_all.csv.gz").set_index("id"), metadata)
        prediction(read(z, "results/forecast.csv"))
