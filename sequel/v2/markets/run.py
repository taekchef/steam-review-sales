"""Offline recalculation. Use --refresh for the three optional upstream extracts."""

import argparse
from hashlib import sha256

import japan
import retail
import stores
from inputs import HERE, np, pd, save


def verify_sources():
    for line in (HERE / "frozen.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if sha256((HERE / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Frozen artifact changed: " + name)


def buyers():
    def read(name):
        return pd.read_csv(HERE / f"frozen/{name}.csv")

    matches = read("buyer_matches")
    balance = read("buyer_balance")
    full = read("ranking_all_folds")
    full["scope"] = "all_folds_" + full.scope
    ranks = pd.concat([read("ranking"), full], ignore_index=True)
    audit = read("ranking_audit")
    cohorts = read("buyer_cohorts")
    m = matches[matches.scope == "main"].iloc[0]
    assert (m.n, m.events, m.brands, m.new_own, m.new_ref, m.old_own, m.old_ref) == (
        1714,
        164,
        113,
        31,
        5,
        4,
        1,
    )
    assert (balance[balance.scope == "main"].smd.abs() < 0.1).all()
    assert (audit[["panel_overlap", "brand_overlap", "publisher_overlap"]] == 0).all().all()
    assert (audit.latest < audit.earliest_cut).all()
    assert (cohorts.n >= cohorts.accounts).all()
    outcomes = []
    for x in matches.itertuples():
        for response in ("new", "old", "before", "new_wide", "other", "net_old"):
            if response == "net_old":
                a = x.old_own - x.before_own
                b = x.old_ref - x.before_ref
            else:
                a = getattr(x, response + "_own")
                b = getattr(x, response + "_ref")
            assert np.isclose((a - b) / x.n, getattr(x, response + "_gap"))
            outcomes.append(
                {
                    "scope": x.scope,
                    "response": response,
                    "observations": x.n,
                    "series": a,
                    "reference": b,
                    "series_pct": 100 * a / x.n,
                    "reference_pct": 100 * b / x.n,
                    "pp": 100 * (a - b) / x.n,
                    "lower": 100 * getattr(x, response + "_ip_lo"),
                    "upper": 100 * getattr(x, response + "_ip_hi"),
                }
            )
    save(outcomes, "results/us_matches.csv")
    scores = []
    for x in ranks.itertuples():
        floor = 1 if x.scope.startswith("all_folds_") else 10
        test = audit[(audit.target == x.target) & (audit.training_y >= floor)]
        if x.scope in ["all", "all_folds_all"]:
            assert (test.testing.sum(), test.testing_y.sum()) == (x.opportunities, x.positive)
        assert np.isclose((x.series - x.activity) / x.selected, x.gain)
        scores.append(
            {
                "target": x.target,
                "scope": x.scope,
                "opportunities": x.opportunities,
                "budget": x.selected,
                "positive": x.positive,
                "positive_per_10000": x.positive / x.opportunities * 10000,
                "activity_hits": x.activity,
                "series_hits": x.series,
                "recall_activity": x.activity / x.positive,
                "recall_series": x.series / x.positive,
                "precision_activity": x.activity / x.selected,
                "precision_series": x.series / x.selected,
                "gain_per_10000_selected": x.gain * 10000,
                "brier_difference": x.series_brier - x.activity_brier,
            }
        )
    save(scores, "results/us_ranking.csv")


def checks():
    exposure = pd.read_csv(HERE / "frozen/ru_exposure.csv").set_index("group")
    assert (
        exposure.loc["outside", ["sku", "sku_days", "units", "priced"]].to_numpy()
        == [444, 26729, 76619, 76619]
    ).all()
    prices = pd.read_csv(HERE / "results/retail_summary.csv")
    pt = prices[prices.term == "post"].set_index("sample")
    assert pt.at["nearest", "price_both"] == pt.at["price_observed", "pairs"] == 358
    assert len(prices[prices["sample"].str.startswith("annual_drop_")]) == 6
    jp = pd.read_csv(HERE / "results/jp_summary.csv")
    e = jp[(jp["sample"] == "extended") & (jp.subset == "all")].iloc[0]
    assert (e.events, e.pairs, e.retained, e.added, e.tightup, e.tightdown, e.tightunclear) == (
        239,
        641,
        143,
        96,
        6,
        20,
        213,
    )
    assert ((jp.up + jp.down + jp.unclear) == jp.events).all()
    assert ((jp.tightup >= jp.up) & (jp.tightdown >= jp.down)).all()
    print("Cross-market checks passed.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--refresh", action="store_true", help="Rebuild frozen inputs from public archives"
    )
    args = parser.parse_args()
    if args.refresh:
        from buyers import panel

        retail.collect()
        japan.collect()
        panel()
    else:
        verify_sources()
    retail.report()
    stores.report()
    japan.report()
    buyers()
    checks()


if __name__ == "__main__":
    main()
