"""Four-week incidence forecast on real 1C sales. Never use future retail prices or release dates."""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, ndcg_score
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ORIGINS = range(15, 144, 4)  # t..t+3 is entirely inside the 147 complete weeks
BLOCKS = (67, 87, 107, 127)


def panel(x, m):
    seed = 27311
    rng = np.random.default_rng(seed)
    keys = sorted(set(x.ip))
    parts = dict(zip(keys, rng.permutation(len(keys)) % 4))
    frames = []
    for t in ORIGINS:
        data = x[
            ["ip", "genre", "scope", "format", "kind", "prior", "v2ref", "week", "work_week"]
        ].copy()
        data["group"] = data.ip.map(parts)
        data["origin"] = t
        data["age"] = np.log1p(np.maximum(t - data.week, 0))
        data["season_c"] = np.cos(2 * np.pi * t / 52)
        data["season_s"] = np.sin(2 * np.pi * t / 52)
        data["elapsed"] = t
        for n in range(3):
            sl = slice(t - 4 - 4 * n, t - 4 * n)
            for field in ("q", "active", "stores", "sales_days"):
                data[f"{field}_{n}"] = m[field][:, sl].sum(1)
            price = m["rub"][:, sl].sum(1) / np.maximum(data[f"q_{n}"].to_numpy(), 1)
            data[f"price_{n}"] = np.log1p(price)
        data["price_diff"] = np.where(
            (data.q_0 > 0) & (data.q_1 > 0), data.price_0 - data.price_1, 0
        )
        data["discount"] = data.price_diff.lt(np.log(0.9)).astype(int)
        data["price_all"] = np.log1p(
            m["rub"][:, t - 12 : t].sum(1) / np.maximum(data.q_0 + data.q_1 + data.q_2, 1)
        )
        # Operator knows previous sales and the first observed sale of every already-selling product.
        # Current 4-week availability of other items in the franchise is known before the forecast.
        for n in (0, 1):
            q = data[f"q_{n}"]
            other = q.groupby(data.ip).transform("sum") - q
            data[f"ip_other_{n}"] = np.log1p(other)
            data[f"ip_share_{n}"] = q / (other + q).clip(lower=1)
            data[f"ip_skus_{n}"] = np.log1p(
                q.gt(0).groupby(data.ip).transform("sum") - q.gt(0).astype(int)
            )
        for k in ("base", "addon", "pack"):
            new = data.work_week.between(t - 4, t - 1) & data.kind.eq(k)
            sales = data.q_0.where(new, 0).groupby(data.ip).transform("sum")
            data["launch_" + k] = np.log1p(sales)
        data["launch"] = (
            data[["launch_" + k for k in ("base", "addon", "pack")]].sum(axis=1) > 0
        ).astype(int)
        data["target_q"] = m["q"][:, t : t + 4].sum(1).astype(int)
        data["now_q"] = data.q_0
        data["target"] = (data.target_q > data.now_q).astype(int)
        eligible = (
            data.kind.eq("base") & data.week.le(t - 12) & ((data.q_0 + data.q_1 + data.q_2) > 0)
        )
        for n in range(3):
            for field in ["q", "stores"]:
                data[f"{field}_{n}"] = np.log1p(data[f"{field}_{n}"])
        frames.append(data[eligible].reset_index())
    panel = pd.concat(frames, ignore_index=True)
    panel["genre"] = pd.Categorical(
        panel["genre"],
        categories=[
            "adventure",
            "education",
            "music",
            "party",
            "puzzle",
            "race",
            "sim",
            "sports",
            "strategy",
        ],
    )
    panel["format"] = pd.Categorical(
        panel["format"], categories=[18, 19, 20, 21, 22, 23, 24, 26, 27, 30, 31]
    )
    assert not panel[["genre", "format"]].isna().any().any()
    panel = pd.get_dummies(panel, columns=["format", "genre"], drop_first=False, dtype=float)
    # Fixed vocabulary of platform/genre levels, no category statistics and no observed franchise IDs.
    own = [
        c
        for c in panel
        if c.startswith(("q_", "active_", "stores_", "sales_days_", "format_", "genre_"))
    ]
    own += ["age", "season_c", "season_s", "elapsed"]
    price = own + [c for c in panel if c.startswith("price_") or c == "discount"]
    family = price + [c for c in panel if c.startswith(("ip_", "launch_"))] + ["launch"]
    assert all(
        c not in family
        for c in ("target", "target_q", "prior", "v2ref", "work_week", "ip", "group")
    )
    return panel, dict(hist=own, price=price, series=family)


def pairwise(train, a, b):
    # Within-origin positive-minus-negative comparisons, no pairs spanning training and evaluation.
    standard = StandardScaler().fit(a)
    aa = standard.transform(a)
    rng = np.random.default_rng(27311)
    diff = []
    y = train.target.to_numpy()
    for _, idx in train.groupby("origin").indices.items():
        win = idx[y[idx] == 1]
        lose = idx[y[idx] == 0]
        if len(win) and len(lose):
            diff.append(aa[np.repeat(win, 3)] - aa[rng.choice(lose, len(win) * 3)])
    delta = np.vstack(diff)
    signs = np.repeat([1, 0], len(delta))
    model = LogisticRegression(C=0.03, fit_intercept=False, max_iter=400)
    model.fit(np.vstack([delta, -delta]), signs)
    return model.decision_function(standard.transform(b))


def ranking(z, save):
    by = []
    for mode, g in z.groupby("mode"):
        gg = g.assign(fold=g.group if mode == "calendar_ip" else 0)
        for (origin, fold), a in gg.groupby(["origin", "fold"]):
            k = int(np.ceil(len(a) * 0.10))
            y = a.target.to_numpy()
            for model in (
                "hist",
                "price",
                "series",
                "series_logit",
                "series_tree",
                "hurdle",
                "rank_score",
            ):
                s = a[model].to_numpy()
                # Expected top-k precision under random tie-breaking at the cut point.
                cut = np.sort(s)[-k]
                first = s > cut
                tie = s == cut
                hits = y[first].sum() + (k - first.sum()) * y[tie].mean()
                by.append(
                    dict(
                        mode=mode,
                        origin=origin,
                        fold=fold,
                        model=model,
                        n=len(y),
                        k=k,
                        positive=y.mean(),
                        precision=hits / k,
                        ndcg=ndcg_score(y[None, :], s[None, :], k=k),
                    )
                )
    out = pd.DataFrame(by)
    save(out, "ranking_folds.csv")
    save(
        out.groupby(["mode", "model"], as_index=False).agg(
            blocks=("k", "size"),
            candidates=("n", "sum"),
            slots=("k", "sum"),
            random_precision=("positive", "mean"),
            precision=("precision", "mean"),
            ndcg=("ndcg", "mean"),
        ),
        "ranking.csv",
    )


def scores(a, p):
    y = a.target.to_numpy()
    prob = a[p].to_numpy()
    both = len(set(y)) == 2
    return dict(
        auc=roc_auc_score(y, prob) if both else np.nan,
        ap=average_precision_score(y, prob) if both else np.nan,
        brier=np.square(y - prob).mean(),
        pred=prob.mean(),
    )


def evaluate(x, m, save, bootstrap):
    d, sets = panel(x, m)
    splits = []
    results = []
    for mode in ("calendar", "calendar_ip"):
        for begin in BLOCKS:
            for group in range(4) if mode == "calendar_ip" else [None]:
                train = d[d.origin + 3 < begin - 4]
                test = d[d.origin.between(begin, begin + 19)]
                if group is not None:
                    train = train[train.group != group]
                    test = test[test.group == group]
                overlap = len(set(train.ip) & set(test.ip))
                assert train.origin.max() + 3 < test.origin.min() - 4
                assert group is None or overlap == 0
                splits.append(
                    dict(
                        mode=mode,
                        begin=begin,
                        held_group=group,
                        train_ends=train.origin.max() + 3,
                        n_train=len(train),
                        n_test=len(test),
                        ips_train=train.ip.nunique(),
                        ips_test=test.ip.nunique(),
                        overlap=overlap,
                    )
                )
                y = train.target
                pred = test[
                    [
                        "sku",
                        "origin",
                        "ip",
                        "scope",
                        "group",
                        "launch",
                        "prior",
                        "v2ref",
                        "now_q",
                        "target_q",
                        "target",
                    ]
                ].copy()
                pred["mode"] = mode
                pred["begin"] = begin
                pred["rate"] = y.mean()
                for label, features in sets.items():
                    a = train[features].to_numpy()
                    b = test[features].to_numpy()
                    logit = make_pipeline(
                        StandardScaler(), LogisticRegression(C=0.15, max_iter=400)
                    )
                    tree = HistGradientBoostingClassifier(
                        max_iter=60,
                        max_leaf_nodes=8,
                        min_samples_leaf=35,
                        learning_rate=0.065,
                        l2_regularization=3,
                        early_stopping=False,
                        random_state=27311,
                    )
                    pred[label + "_logit"] = logit.fit(a, y).predict_proba(b)[:, 1]
                    pred[label + "_tree"] = tree.fit(a, y).predict_proba(b)[:, 1]
                    pred[label] = (pred[label + "_logit"] + pred[label + "_tree"]) * 0.5
                # Alternative factorizations use exactly the same history and the full feature set.
                assert label == "series"
                any_sale = train.target_q.gt(0).to_numpy()
                positive_base = train.now_q.gt(0).to_numpy()
                on = any_sale & positive_base
                p1 = clone(tree).fit(a, any_sale.astype(int)).predict_proba(b)[:, 1]
                p2 = clone(tree).fit(a[on], y.to_numpy()[on]).predict_proba(b)[:, 1]
                pred["hurdle"] = p1 * np.where(test.now_q.gt(0), p2, 1.0)
                pred["rank_score"] = pairwise(train, a, b)
                results.append(pred)
    z = pd.concat(results, ignore_index=True)
    assert not z.duplicated(["sku", "origin", "mode"]).any()
    assert len(z) == 2 * d.origin.ge(BLOCKS[0]).sum()
    save(splits, "forecast_folds.csv")
    save(z, "forecast_predictions.csv.gz")
    ranking(z, save)
    metrics = []
    for key, a in z.groupby("mode"):
        groups = {
            "all": a,
            "core": a[a.scope == "core"],
            "new_labels": a[a.prior == 0],
            "never_used": a[(a.prior + a.v2ref) == 0],
            "recent_entry": a[a.launch == 1],
            "active": a[a.now_q > 0],
            "dormant": a[a.now_q == 0],
            **{str(k): g for k, g in a.groupby("begin")},
        }
        for subset, s in groups.items():
            if len(s) == 0:
                continue
            for p in [
                "rate",
                "hurdle",
                *[c for label in sets for c in (label, label + "_logit", label + "_tree")],
            ]:
                info = dict(
                    mode=key,
                    subset=subset,
                    model=p,
                    n=len(s),
                    skus=s.sku.nunique(),
                    ips=s.ip.nunique(),
                    positive=s.target.mean(),
                    **scores(s, p),
                )
                if p in sets or p == "hurdle" or p.endswith("_tree"):
                    ref = {
                        "hist": "rate",
                        "price": "hist",
                        "series": "price",
                        "hurdle": "series_tree",
                        "hist_tree": "rate",
                        "price_tree": "hist_tree",
                        "series_tree": "price_tree",
                    }[p]
                    diff = np.square(s.target - s[ref]) - np.square(s.target - s[p])
                    info.update(previous=ref, brier_gain=diff.mean())
                    info["lo"], info["hi"] = bootstrap(s.ip, diff)
                metrics.append(info)
    r = pd.DataFrame(metrics)
    save(r, "forecast.csv")
    print(
        r[(r.model.isin(sets)) & (r.subset.isin(["all", "core", "recent_entry"]))]
        .round(5)
        .to_string(index=False)
    )
