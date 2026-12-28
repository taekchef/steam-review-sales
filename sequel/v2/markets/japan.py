"""Famitsu weekly chart extension with conditional bounds and cumulative consistency checks."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from zipfile import ZipFile

from inputs import BASE, HERE, pd, save, source

# New family labels reviewed on the printed titles, before looking at window changes.
EXTRA = """SilentHill silenthill
Castlevania castlevania 悪魔城ドラキュラ
MLB mlbtheshow
ModelDebut modeldebut
F1 f12021 f122 f123
Ark arksurvival arkultimate
CodeVein codevein
EDF 地球防衛軍 earthdefenseforce
Judge judgeeyes lostjudgment
StarWars starwars スターウォーズ
Fuga 戦場のフーガ
NintendoSports nintendoswitchsports
Somnium ソムニウムファイル
Forza forzahorizon
RType rtype
FootballManager footballmanager
KOF thekingoffighters
SniperElite sniperelite
LittleNightmares リトルナイトメア
MetalGear metalgearsolid メタルギアソリッド
CapcomFight カプコンファイティングコレクション
NinjaGaiden ninjagaiden
Nioh 仁王2 仁王3
Shikigami 式神の城
Pokemon 名探偵ピカチュウ
Nier nierreplicant
Horizon horizoncallofthemountain
Tales talesofarise
AceCombat エースコンバット acecombat
Yoshi ヨッシー
DOA デッドオアアライブ
DMC デビルメイクライ
Summiko すみっコぐらし
Quints 五等分の花嫁
Yohane 幻日のヨハネ
Sisters 制服カノジョ
Rail 鉄道にっぽん
Neptunia ネプテューヌ
Utawareru うたわれるもの
Wand ワンドオブフォーチュン
Dokapon ドカポン
Kana あやかしごはん
Blackish blackishhouse
Catch 逃走中
Fuuraiki 風雨来記
Katamari 塊魂
Shiro 白き鋼鉄のx
Atrain a列車で行こう
Culdcept カルドセプト
RainCode レインコード
Smt 真・女神転生
TennisPrince テニスの王子様
Beyblade ベイブレードエックス
AttackOnTitan 進撃の巨人
Eiyuden 百英雄伝
Bravely ブレイブリーデフォルト
Eve eveghost everebirthterror
LIS lifeisstrange
Warrior ガンヴォルト
Yomawari 夜廻
YS イースオリジン イースメモワール イースセルセタ
Remnant remnantii レムナント
Radiant ラディアンテイル
Bishana ビルシャナ戦姫
Rainbow レインボーシックス
Mana 聖剣伝説
Monsters 最強王図鑑
Konosuba この素晴らしい世界に祝福を
Versus 終遠のヴィルシュ
SimTrain 電車でgo
FamiDetective ファミコン探偵倶楽部
SummerPockets summerpockets
DragonsDogma ドラゴンズドグマ
Irem アイレムコレクション
BattleSpirit バトルスピリッツ
Bloodstained bloodstained
DOOM doometernal doomthedarkages
Pio ピオフィオーレ
Matsurika マツリカの炯
Brawler くにおくん
FarCry ファークライ
Wizardry wizardry ウィザードリィ
LittleK ぎゃるがん
Uchronia 泡沫のユークロニア
"""


# Normalize spelling as in the original chart crosswalk.
def key(s):
    s = (
        unicodedata.normalize("NFKC", str(s).replace("®", "").replace("™", "").replace("©", ""))
        .strip()
        .casefold()
    )
    return re.sub(r"[^a-z0-9\u3040-\u9fff\uac00-\ud7a3\u0400-\u04ff]+", "", s)


def collect():
    # Read the original aliases as text, never execute code from the archive.
    with ZipFile(next(BASE.glob("*多市场*.zip"))) as arc:
        code = arc.read(next(f for f in arc.namelist() if f.endswith("/jp_labels.py"))).decode()
    aliases = code.split('terms="""')[1].split('"""')[0]

    def words(s):
        return [(k, name) for line in s.splitlines() for name, *rest in [line.split()] for k in rest]

    orig = words(aliases)
    added = words(EXTRA)

    def label(s, aliases):
        return next((a for k, a in aliases if k in s), "")

    z = source("jp")
    rows = []
    digest = hashlib.sha256()
    for f in sorted(z.namelist()):
        if "/Json/" not in f or not f.endswith(".json"):
            continue
        a, b = map(pd.Timestamp, Path(f).stem.split("__"))
        raw = z.read(f)
        digest.update(raw)
        t = json.loads(raw)["software"]
        if (
            (b - a).days != 6
            or len(t) not in (10, 30)
            or [x["rank"] for x in t] != list(range(1, len(t) + 1))
        ):
            continue
        for r in t:
            rows.append(dict(**r, n=len(t), monday=str(a.date())))
    assert digest.hexdigest() == "16a8c7f24ca21099b2473bb26953ab81a2aa224356f929cad8f2824f8cd7bcb0"
    jp = pd.DataFrame(rows)
    jp["key"] = jp.title.map(key)
    jp["brand"] = jp.key.map(lambda s: label(s, orig))
    jp["legacy"] = jp.brand != ""
    jp.loc[~jp.legacy, "brand"] = jp.key[~jp.legacy].map(lambda s: label(s, added))
    jp["platform"] = jp.platform.str.replace("Switch2", "Switch 2", regex=False)
    jp["t"] = (pd.to_datetime(jp.monday) - pd.Timestamp("2019-01-07")).dt.days // 7
    assert jp.t.nunique() == 400
    assert len(jp[(jp.n == 30) & jp.legacy]) == 7526
    labels = jp[jp["brand"] != ""].copy()
    cal = jp.groupby("t").agg(
        limit=("num_past", "min"),
        n=("n", "size"),
        monday=("monday", "first"),
        sorted_ok=("num_past", lambda x: x.is_monotonic_decreasing),
    )
    all_rows = []
    for sample, only30, oldlabels, ordered in [
        ("legacy", True, True, False),
        ("mixed", False, True, False),
        ("extended", False, False, False),
        ("ordered", False, False, True),
    ]:
        weeks = cal[(cal.n.eq(30) | (not only30)) & (cal.sorted_ok | (not ordered))]
        p = labels[(labels.legacy | (not oldlabels)) & labels.t.isin(weeks.index)]
        if not oldlabels:
            p = p[~p.key.str.contains("astroneer|sonicwings")]
        panel = build(p, weeks)
        panel["sample"] = sample
        all_rows.append(panel)
    pairs = pd.concat(all_rows, ignore_index=True)
    save(pairs, "frozen/jp_bounds.csv.gz")


def build(p, cal):
    avail = set(cal.index)
    limits = cal.limit.to_dict()
    cache = p.groupby(["platform", "key", "t"]).num_past.sum().to_dict()
    first = p.groupby(["platform", "key"]).t.min().to_dict()
    debuts = p[p.is_new & ~p.duplicated(["platform", "key"])]
    # For each absent span bracketed by two observations, retain only feasible stock differences.
    spans = {}
    for (dev, k), v in p.groupby(["platform", "key"]):
        if v.t.duplicated().any():
            continue
        prev = None
        for cur in v.itertuples():
            if prev is not None and cur.t > prev.t + 1:
                gap = set(range(prev.t + 1, cur.t))
                amount = cur.num_total - prev.num_total - cur.num_past
                if (
                    gap <= avail
                    and 0 <= amount <= sum(limits[t] for t in gap)
                    and prev.num_total >= prev.num_past
                    and not cur.is_new
                ):
                    spans.setdefault((dev, k), []).append((gap, amount))
            prev = cur
    out = []
    for (brand, t), g in debuts.groupby(["brand", "t"]):
        left = set(range(t - 4, t))
        right = set(range(t, t + 4))
        if not (left | right) <= avail:
            continue
        older = p[(p.brand == brand) & (~p.key.isin(set(g.key))) & p.t.between(t - 52, t - 1)]
        for (hw, k), sub in older.groupby(["platform", "key"]):
            item = {
                "event": brand + "@" + str(t),
                "brand": brand,
                "monday": cal.monday.at[t],
                "new": " / ".join(sorted(set(g.title))),
                "publisher": g.publisher.iat[0],
                "old": sub.title.iat[-1],
                "platform": hw,
                "early": int(first[hw, k] <= t - 4),
                "has10": int(any(cal.n.at[i] == 10 for i in left | right)),
                "extra": int((~g.legacy).any() or (~sub.legacy).any()),
            }
            for label, window in [("h", left), ("y", right)]:
                observed = {a for a in window if (hw, k, a) in cache}
                floor = sum(cache[hw, k, a] for a in observed)
                high = floor + sum(limits[a] for a in window - observed)
                lo, hi = floor, high
                for gap, total in spans.get((hw, k), []):
                    overlap = window & gap
                    if not overlap:
                        continue
                    room = sum(limits[a] for a in overlap)
                    lo += max(0, total - sum(limits[a] for a in gap - overlap))
                    hi -= room - min(room, total)
                assert floor <= lo <= hi <= high
                item.update(
                    {
                        label + "_listed": len(observed),
                        label + "_lo": floor,
                        label + "_hi": high,
                        label + "_tightlo": lo,
                        label + "_tighthi": hi,
                    }
                )
            out.append(item)
    return pd.DataFrame(out)


def report():
    v = pd.read_csv(HERE / "frozen/jp_bounds.csv.gz")
    original = set(v.event[v["sample"] == "legacy"])
    results = []
    for sample, g in v.groupby("sample"):
        for label, b in [
            ("all", g),
            ("prior_full", g[g.early == 1]),
            ("new_events", g[~g.event.isin(original)]),
            ("non_nintendo", g[~g.publisher.isin(["任天堂", "ポケモン"])]),
        ]:
            if b.empty:
                continue
            h = b.groupby("event").sum(numeric_only=True)
            row = {
                "sample": sample,
                "subset": label,
                "events": len(h),
                "publishers": b.publisher.nunique(),
                "brands": b.brand.nunique(),
                "pairs": len(b),
                "seen": ((h.y_listed + h.h_listed) > 0).sum(),
                "added": len(set(h.index) - original),
                "retained": len(set(h.index) & original),
                "tighter": (
                    (h.h_tightlo > h.h_lo)
                    | (h.y_tightlo > h.y_lo)
                    | (h.h_tighthi < h.h_hi)
                    | (h.y_tighthi < h.y_hi)
                ).sum(),
            }
            for flag in ("", "tight"):
                up = (h["y_" + flag + "lo"] > h["h_" + flag + "hi"]).sum()
                down = (h["h_" + flag + "lo"] > h["y_" + flag + "hi"]).sum()
                row.update({flag + "up": up, flag + "down": down, flag + "unclear": len(h) - up - down})
            if sample == "legacy" and label == "all":
                assert (len(h), len(b), row["up"], row["down"]) == (145, 427, 3, 16)
            results.append(row)
    print(pd.DataFrame(results).to_string(index=False))
    save(results, "results/jp_summary.csv")


if __name__ == "__main__":
    collect()
    report()
