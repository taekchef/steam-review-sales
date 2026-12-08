"""Reproduce game features, chronological forecasts and paired comparisons offline."""

import argparse
import gzip
import json
import re

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from sample import DATA, ROOT


RESULTS = ROOT / "results"
TEST_START = pd.Timestamp("2024-05-01")
TECHNICAL = re.compile(
    r"\b(?:crash(?:es|ed|ing)?|stutter(?:s|ed|ing)?|glitch(?:es|y)?|buggy|"
    r"game[- ]breaking bugs?|frame ?drops?|low fps|fps drops?|laggy|disconnect(?:s|ed|ing)?)\b"
    r"|闪退|閃退|卡顿|卡頓|掉[帧幀]|崩溃|崩潰|优化差|優化差|断线|斷線", re.I)
CONTENT = re.compile(
    r"\b(?:boring|repetitive|tedious|grindy|shallow|lack of content|"
    r"lacks content|not enough content|too little content)\b"
    r"|无聊|無聊|枯燥|内容太少|內容太少|内容重复|內容重複|玩法单一|玩法單一", re.I)
BASE = ["log_reviews", "approval"]
TIME = ["log_median_minutes", "short_share"]
TEXT = ["tech_share", "content_share"]
MODELS = {"baseline": BASE, "playtime": BASE + TIME, "pain": BASE + TEXT, "combined": BASE + TIME + TEXT,
          "count_only": ["log_reviews"], "approval_only": ["approval"]}


def make_features(games):
    features = []
    audit_rows = []
    rng = np.random.default_rng(20261208)
    for game in games.itertuples():
        filename = DATA / "source" / "reviews" / f"{game.app_id}_{game.release_day}.json.gz"
        with gzip.open(filename, "rt", encoding="utf-8") as source:
            package = json.load(source)
        if package.get("schema") != 2 or package["app_id"] != game.app_id or package["release_day"] != game.release_day:
            raise ValueError(f"Review snapshot mismatch for {game.app_id}")
        records = package["reviews"]
        start, end = package["start_utc"], package["end_utc"]
        if len({row["id"] for row in records}) != len(records) or any(
            not (x["steam_purchase"] and x["voted_up"] is False and
                 x["language"] in package["languages"] and start <= x["created"] <= end) for x in records
        ):
            raise ValueError(f"Duplicate or out-of-window review for {game.app_id}")
        if package["returned_unique"] != len(records) + len(package["rejected"]):
            raise ValueError(f"Review reconciliation failed for {game.app_id}")
        observed = [r for r in records if r["updated"] is not None and r["created"] <= r["updated"] <= end]
        minutes = [r["minutes"] for r in observed if r["minutes"] is not None and r["minutes"] >= 0]
        texts = [r for r in observed if r["text"] and r["text"].strip()]
        tagged = [(r, bool(TECHNICAL.search(r["text"])), bool(CONTENT.search(r["text"]))) for r in texts]
        tech_n = sum(tech for _, tech, _ in tagged)
        content_n = sum(content for _, _, content in tagged)
        features.append(dict(app_id=game.app_id, steam_index_total=package["api_total"],
                             returned_unique=package["returned_unique"], rejected_filter=len(package["rejected"]),
                             index_minus_returned=package["api_total"] - package["returned_unique"],
                             negative_retrieved=len(records), unchanged_as_of_cutoff=len(observed),
                             timing_n=len(minutes), text_n=len(texts), median_minutes=np.median(minutes) if minutes else np.nan,
                             short_n=sum(m < 120 for m in minutes), tech_n=tech_n, content_n=content_n))
        if pd.Timestamp(game.release_day) < TEST_START:
            for match in (False, True):
                pool = [r for r, tech, content in tagged if (tech or content) == match]
                if pool:
                    row = pool[rng.integers(len(pool))]
                    display = row["text"]
                    if display.lstrip().startswith(("=", "+", "-", "@")):
                        display = "'" + display
                    audit_rows.append(dict(review_id=row["id"], language=row["language"], text=display,
                                           A_技术="", A_内容="", B_技术="", B_内容=""))
    audit = pd.DataFrame(audit_rows).sample(frac=1, random_state=20261208)
    # This is an editable input. Preserve any labels the team adds on a later run.
    coding_path = DATA / "差评双人编码.csv"
    if not coding_path.exists():
        audit.to_csv(coding_path, index=False, encoding="utf-8-sig")
    return pd.DataFrame(features)


def build_frame():
    games = pd.read_csv(DATA / "games.csv").query('status == "eligible"').copy()
    panel = games.merge(make_features(games), on="app_id", validate="one_to_one")
    panel["short_share"] = panel.short_n.div(panel.timing_n.where(panel.timing_n > 0))
    panel["tech_share"] = panel.tech_n.div(panel.text_n.where(panel.text_n > 0))
    panel["content_share"] = panel.content_n.div(panel.text_n.where(panel.text_n > 0))
    panel["log_reviews"] = np.log1p(panel.archive_reviews_d7)
    panel["approval"] = panel.archive_approval_pct_d7 / 100
    panel["log_median_minutes"] = np.log1p(panel.median_minutes)
    panel["evaluation_group"] = np.where(pd.to_datetime(panel.release_day) >= TEST_START, "test", "earlier")
    panel.to_csv(DATA / "panel.csv", index=False, encoding="utf-8-sig")
    survey = panel[["app_id", "name", "release_day", "day7", "day60"]].copy()
    for col in ["steam_cumulative_units_d7", "steam_cumulative_units_d60", "gross_or_net",
                "channels_and_products", "reporting_timezone", "evidence_reference"]:
        survey[col] = ""
    survey_path = DATA / "发行商实售核对.csv"
    if not survey_path.exists():
        survey.to_csv(survey_path, index=False, encoding="utf-8-sig")


def forecasts(panel):
    out = []
    for protocol in ("expanding", "fixed", "expanding_clean_api"):
        population = panel
        if protocol == "expanding_clean_api":
            population = panel[(panel.index_minus_returned == 0) & (panel.rejected_filter == 0)]
        tests = population[population.evaluation_group == "test"]
        for origin, cohort in tests.groupby("day7"):
            cutoff = TEST_START if protocol == "fixed" else pd.Timestamp(origin)
            train = population[pd.to_datetime(population.day60) < cutoff]
            y = np.log1p(train.estimated_d8_60)
            predictions = {}
            for model, columns in MODELS.items():
                fit = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                    StandardScaler(), Ridge(alpha=1.0))
                fit.fit(train[columns], y)
                predictions[model] = np.maximum(fit.predict(cohort[columns]), 0)
            # A separate benchmark for a researcher who has the day-7 sales estimate.
            multiple = (train.estimated_d8_60 / train.estimated_d7).median()
            predictions["sales_ratio"] = np.log1p(cohort.estimated_d7.to_numpy() * multiple)
            for model, log_pred in predictions.items():
                for row, pred in zip(cohort.itertuples(), log_pred):
                    out.append(dict(protocol=protocol, model=model, app_id=row.app_id, name=row.name,
                                    forecast_as_of=origin, training_cutoff_exclusive=cutoff.date(),
                                    latest_training_day60=train.day60.max(), train_games=len(train),
                                    target_estimated_units=row.estimated_d8_60, prediction_units=np.expm1(pred),
                                    absolute_log_error=abs(pred - np.log1p(row.estimated_d8_60)),
                                    absolute_units_error=abs(np.expm1(pred) - row.estimated_d8_60)))
    return pd.DataFrame(out)


def evaluate(predictions):
    summaries = []
    for protocol, data in predictions.groupby("protocol", sort=False):
        baseline = data[data.model == "baseline"].set_index("app_id").sort_index()
        n = len(baseline)
        samples = np.random.default_rng(20261208).integers(n, size=(10000, n))
        for model, values in data.groupby("model", sort=False):
            values = values.set_index("app_id").sort_index()
            if not values.index.equals(baseline.index):
                raise ValueError("Compared models have different test games")
            gains = (baseline.absolute_log_error - values.absolute_log_error).to_numpy()
            lo, hi = np.quantile(gains[samples].mean(axis=1), [0.025, 0.975])
            summaries.append(dict(protocol=protocol, model=model, test_games=n, min_train=values.train_games.min(),
                                  max_train=values.train_games.max(), mean_log_error=values.absolute_log_error.mean(),
                                  median_absolute_units=values.absolute_units_error.median(),
                                  games_improved=(gains > 0).sum(), mean_log_error_reduction=gains.mean(),
                                  paired_ci_low=lo, paired_ci_high=hi))
    return pd.DataFrame(summaries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild-panel", action="store_true", help="Read frozen individual review snapshots and re-extract features")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    if args.rebuild_panel:
        build_frame()
    panel = pd.read_csv(DATA / "panel.csv", float_precision="round_trip")
    predicted = forecasts(panel)
    scores = evaluate(predicted)
    predicted.to_csv(RESULTS / "predictions.csv", index=False, encoding="utf-8-sig")
    scores.to_csv(RESULTS / "comparison.csv", index=False, encoding="utf-8-sig")
    print(panel[["negative_retrieved", "unchanged_as_of_cutoff", "timing_n", "text_n"]].sum().to_string())
    print(scores.round(4).to_string(index=False))
