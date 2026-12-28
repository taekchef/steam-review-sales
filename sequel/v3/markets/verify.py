"""Independent checks for sign aggregation, chronology, and forecasts without model refitting."""

from run import OUT, read, build, np, pd, N_WEEKS
from forecast import panel


def main():
    x, weekly, _ = read()
    x = x[x.scope.isin(["core", "extended"]) & x.units.gt(0)].copy()
    m = build(x, weekly)
    n = pd.read_csv(OUT / "neighbors.csv")
    flow = pd.read_csv(OUT / "event_flow.csv")
    assert not n.duplicated(["event", "sku", "donor"]).any()
    assert (x.loc[n.sku, "ip"].to_numpy() != x.loc[n.ref, "ip"].to_numpy()).all()
    assert (x.loc[n.sku, "genre"].to_numpy() == x.loc[n.ref, "genre"].to_numpy()).all()
    assert (n.t >= 10).all() and (n.t <= N_WEEKS - 8).all()
    for _, g in flow[flow.isolated_first].groupby("ip"):
        assert (np.diff(np.sort(g.t.to_numpy())) >= 18).all()
    # Recompute each event's primary comparison from weekly sales, without the time-slice engine.
    qty = weekly.pivot(index="sku", columns="week", values="q").fillna(0)
    a = n[n["rank"] == 1].copy()
    for c in ["sku", "ref"]:
        amounts = np.array(
            [
                qty.loc[i, t : t + 7].sum() - qty.loc[i, t - 10 : t - 3].sum()
                for i, t in zip(a[c], a.t)
            ]
        )
        a["growth_" + c] = (amounts > 0).astype(float)
    a["gap"] = a.growth_sku - a.growth_ref
    check = a.groupby("event").gap.mean()
    detail = pd.read_csv(OUT / "by_event.csv.gz")
    d = detail[(detail.method == "nearest") & (detail.period == "eight")].set_index("event")
    assert np.allclose(check, (d.grow_a - d.grow_b).reindex(check.index), atol=1e-10)
    # Verify suffix perturbations cannot change previously available model inputs.
    all_rows, features = panel(x, m)
    cut = 107
    alt = {k: v.copy() for k, v in m.items()}
    for v in alt.values():
        v[:, cut:] = 999
    test, other = panel(x, alt)
    cols = ["origin", "sku"] + features["series"]
    assert other == features
    assert all_rows.loc[all_rows.origin <= cut, cols].equals(test.loc[test.origin <= cut, cols])
    assert not all_rows.loc[all_rows.origin == cut, "target_q"].equals(
        test.loc[test.origin == cut, "target_q"]
    )
    splits = pd.read_csv(OUT / "forecast_folds.csv")
    assert (splits.train_ends < splits.begin - 4).all()
    assert (splits.loc[splits["mode"] == "calendar_ip", "overlap"] == 0).all()
    pred = pd.read_csv(OUT / "forecast_predictions.csv.gz")
    forecasts = pd.read_csv(OUT / "forecast.csv")
    for mode, g in pred.groupby("mode"):
        assert not g.duplicated(["sku", "origin"]).any()
        assert g.target.eq(g.target_q.gt(g.now_q)).all()
        summary = forecasts[(forecasts["mode"] == mode) & (forecasts.subset == "all")]
        for r in summary.itertuples():
            assert np.isclose(np.square(g.target - g[r.model]).mean(), r.brier, rtol=0, atol=1e-10)
    print(f"Reconciled {len(d)} event gaps and {len(pred)} model rows in two evaluation designs.")


if __name__ == "__main__":
    main()
