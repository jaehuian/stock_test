"""연도별 Feature 재선정과 미래정보 없는 순위 앙상블."""

from __future__ import annotations

import numpy as np
import pandas as pd

from feature_research.config import FeatureResearchConfig
from feature_research.validation import (
    remove_correlated_features,
    validate_features,
)


def _empirical_percentile(
    training_values: pd.Series,
    test_values: pd.Series,
    direction: float,
) -> pd.Series:
    training = (training_values.dropna().astype(float) * direction).sort_values()
    if training.empty:
        return pd.Series(np.nan, index=test_values.index)
    values = test_values.astype(float) * direction
    positions = np.searchsorted(training.to_numpy(), values.to_numpy(), side="right")
    return pd.Series(positions / len(training), index=test_values.index)


def build_walk_forward_scores(
    database: pd.DataFrame,
    registry: pd.DataFrame,
    config: FeatureResearchConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    years = sorted(database["date"].dt.year.unique())
    score_rows: list[pd.DataFrame] = []
    selection_rows: list[dict[str, object]] = []

    for year in years:
        training = database[database["date"].dt.year < year].copy()
        if not training.empty:
            last_signal_date = training["date"].max()
            training = training[training["date"] < last_signal_date]
        training_years = sorted(training["date"].dt.year.unique())
        if len(training_years) < config.walk_forward_min_years:
            continue
        test = database[database["date"].dt.year == year].copy()
        if test.empty:
            continue

        validation, _, _ = validate_features(
            training,
            registry,
            "target_next_open_to_close",
            config,
        )
        selected, removals = remove_correlated_features(
            training,
            validation,
            config,
        )
        metadata = validation.set_index("feature")
        cross_features = [
            feature
            for feature in selected
            if metadata.loc[feature, "validation_scope"] == "cross_sectional"
        ]
        time_features = [
            feature
            for feature in selected
            if metadata.loc[feature, "validation_scope"] == "time_series"
        ]

        for feature in selected:
            selection_rows.append(
                {
                    "test_year": int(year),
                    "training_start": int(training_years[0]),
                    "training_end": int(training_years[-1]),
                    "training_last_signal_date": str(training["date"].max().date()),
                    "feature": feature,
                    "group": metadata.loc[feature, "group"],
                    "validation_scope": metadata.loc[
                        feature, "validation_scope"
                    ],
                    "ic": float(metadata.loc[feature, "ic"]),
                    "direction": float(metadata.loc[feature, "direction"]),
                    "feature_importance": float(
                        metadata.loc[feature, "feature_importance"]
                    ),
                    "correlation_removals": int(len(removals)),
                }
            )

        result = test[["date", "symbol"]].copy()
        cross_scores = []
        for feature in cross_features:
            direction = float(metadata.loc[feature, "direction"])
            oriented = test[feature].astype(float) * direction
            rank = oriented.groupby(test["date"]).rank(pct=True, method="average")
            cross_scores.append(rank.rename(feature))
        if cross_scores:
            result["feature_score"] = (
                pd.concat(cross_scores, axis=1).mean(axis=1) * 100.0
            )
        else:
            result["feature_score"] = np.nan

        time_scores = []
        for feature in time_features:
            direction = float(metadata.loc[feature, "direction"])
            training_daily = training.groupby("date")[feature].first()
            test_daily = test.groupby("date")[feature].first()
            percentile = _empirical_percentile(
                training_daily,
                test_daily,
                direction,
            )
            time_scores.append(percentile.rename(feature))
        if time_scores:
            regime = pd.concat(time_scores, axis=1).mean(axis=1)
            gate = (regime >= 0.5).rename("feature_market_gate").reset_index()
            result = result.merge(gate, on="date", how="left")
        else:
            result["feature_market_gate"] = True

        result["selected_cross_feature_count"] = len(cross_features)
        result["selected_time_feature_count"] = len(time_features)
        result["test_year"] = int(year)
        score_rows.append(result)

    scores = pd.concat(score_rows, ignore_index=True) if score_rows else pd.DataFrame()
    selections = pd.DataFrame(selection_rows)
    return scores, selections


def build_static_feature_score(
    database: pd.DataFrame,
    feature: str,
    direction: float,
) -> pd.DataFrame:
    result = database[["date", "symbol"]].copy()
    oriented = database[feature].astype(float) * direction
    result["feature_score"] = (
        oriented.groupby(database["date"]).rank(pct=True, method="average") * 100.0
    )
    result["feature_market_gate"] = True
    return result
