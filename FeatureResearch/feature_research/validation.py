"""Feature 단독 예측력 검증과 중복 제거."""

from __future__ import annotations

import numpy as np
import pandas as pd

from feature_research.config import FeatureResearchConfig


def _mutual_information(
    feature: pd.Series,
    target: pd.Series,
    config: FeatureResearchConfig,
) -> float:
    valid = pd.DataFrame({"feature": feature, "target": target}).replace(
        [np.inf, -np.inf], np.nan
    ).dropna()
    if len(valid) < config.min_feature_observations:
        return 0.0
    if len(valid) > config.mutual_information_sample:
        valid = valid.sample(
            config.mutual_information_sample,
            random_state=config.random_seed,
        )
    try:
        feature_bins = pd.qcut(
            valid["feature"].rank(method="first"),
            10,
            labels=False,
            duplicates="drop",
        )
        target_bins = pd.qcut(
            valid["target"].rank(method="first"),
            10,
            labels=False,
            duplicates="drop",
        )
        contingency = pd.crosstab(feature_bins, target_bins).to_numpy(dtype=float)
        joint = contingency / contingency.sum()
        feature_probability = joint.sum(axis=1, keepdims=True)
        target_probability = joint.sum(axis=0, keepdims=True)
        independent = feature_probability @ target_probability
        positive = joint > 0
        return float((joint[positive] * np.log(joint[positive] / independent[positive])).sum())
    except (ValueError, ZeroDivisionError):
        return 0.0


def _safe_qcut(values: pd.Series, quantiles: int) -> pd.Series:
    valid = values.notna()
    result = pd.Series(np.nan, index=values.index)
    if valid.sum() < quantiles:
        return result
    ranks = values[valid].rank(method="first")
    try:
        result.loc[valid] = pd.qcut(
            ranks,
            quantiles,
            labels=False,
            duplicates="drop",
        ) + 1
    except ValueError:
        pass
    return result


def _cross_sectional_metrics(
    data: pd.DataFrame,
    feature: str,
    target: str,
    config: FeatureResearchConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float]]:
    valid = data[["date", feature, target]].replace(
        [np.inf, -np.inf], np.nan
    ).dropna()
    counts = valid.groupby("date")[feature].transform("count")
    valid = valid[counts >= config.min_cross_section]

    daily_rows = []
    quantile_rows = []
    for date, group in valid.groupby("date", sort=True):
        if group[feature].nunique() < 2 or group[target].nunique() < 2:
            continue
        spearman = group[feature].rank().corr(group[target].rank())
        pearson = group[feature].corr(group[target], method="pearson")
        daily_rows.append({"date": date, "ic": spearman, "pearson": pearson})
        quantiles = _safe_qcut(group[feature], config.quantiles)
        quantile_data = pd.DataFrame(
            {"quantile": quantiles, "target_return": group[target]}
        ).dropna()
        if not quantile_data.empty:
            aggregated = quantile_data.groupby("quantile")["target_return"].mean()
            for quantile, value in aggregated.items():
                quantile_rows.append(
                    {
                        "date": date,
                        "quantile": int(quantile),
                        "return": float(value),
                    }
                )
    daily = pd.DataFrame(daily_rows)
    quantile = pd.DataFrame(quantile_rows)
    if daily.empty:
        return daily, quantile, {}

    mean_ic = float(daily["ic"].mean())
    direction = 1.0 if mean_ic >= 0 else -1.0
    oriented = valid[feature] * direction
    percentile = oriented.groupby(valid["date"]).rank(pct=True, method="average")
    selected = valid[percentile >= 1.0 - config.top_fraction]
    hit_rate = float((selected[target] > 0).mean()) if not selected.empty else 0.0
    baseline_hit = float((valid[target] > 0).mean())
    quantile_mean = (
        quantile.groupby("quantile")["return"].mean()
        if not quantile.empty
        else pd.Series(dtype=float)
    )
    raw_spread = (
        float(quantile_mean.iloc[-1] - quantile_mean.iloc[0])
        if len(quantile_mean) >= 2
        else 0.0
    )
    return daily, quantile, {
        "ic": mean_ic,
        "pearson": float(daily["pearson"].mean()),
        "hit_rate": hit_rate,
        "baseline_hit_rate": baseline_hit,
        "hit_improvement": hit_rate - baseline_hit,
        "quantile_spread": raw_spread * direction,
        "direction": direction,
        "observations": float(len(valid)),
    }


def _time_series_metrics(
    data: pd.DataFrame,
    feature: str,
    target: str,
    config: FeatureResearchConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float]]:
    collapsed = (
        data[["date", feature, target]]
        .replace([np.inf, -np.inf], np.nan)
        .groupby("date", as_index=False)
        .agg({feature: "first", target: "mean"})
        .dropna()
    )
    if len(collapsed) < 30 or collapsed[feature].nunique() < 2:
        return pd.DataFrame(), pd.DataFrame(), {}

    collapsed["year"] = collapsed["date"].dt.year
    yearly = []
    for year, group in collapsed.groupby("year"):
        if len(group) < 20:
            continue
        yearly.append(
            {
                "year": int(year),
                "ic": group[feature].rank().corr(group[target].rank()),
                "pearson": group[feature].corr(group[target], method="pearson"),
            }
        )
    daily = pd.DataFrame(yearly)
    spearman = collapsed[feature].rank().corr(collapsed[target].rank())
    pearson = collapsed[feature].corr(collapsed[target], method="pearson")
    direction = 1.0 if spearman >= 0 else -1.0
    oriented = collapsed[feature] * direction
    threshold = oriented.quantile(1.0 - config.top_fraction)
    selected = collapsed[oriented >= threshold]
    hit_rate = float((selected[target] > 0).mean())
    baseline_hit = float((collapsed[target] > 0).mean())
    collapsed["quantile"] = _safe_qcut(collapsed[feature], config.quantiles)
    quantile = (
        collapsed.dropna(subset=["quantile"])
        .groupby("quantile", as_index=False)[target]
        .mean()
        .rename(columns={target: "return"})
    )
    quantile["date"] = pd.NaT
    raw_spread = (
        float(quantile["return"].iloc[-1] - quantile["return"].iloc[0])
        if len(quantile) >= 2
        else 0.0
    )
    return daily, quantile[["date", "quantile", "return"]], {
        "ic": float(spearman),
        "pearson": float(pearson),
        "hit_rate": hit_rate,
        "baseline_hit_rate": baseline_hit,
        "hit_improvement": hit_rate - baseline_hit,
        "quantile_spread": raw_spread * direction,
        "direction": direction,
        "observations": float(len(collapsed)),
    }


def validate_features(
    database: pd.DataFrame,
    registry: pd.DataFrame,
    target: str,
    config: FeatureResearchConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    validation_rows: list[dict[str, object]] = []
    yearly_rows: list[pd.DataFrame] = []
    quantile_rows: list[pd.DataFrame] = []

    for feature_row in registry.itertuples(index=False):
        feature = feature_row.feature
        if database[feature].notna().sum() < config.min_feature_observations:
            continue
        if feature_row.validation_scope == "time_series":
            yearly, quantile, metrics = _time_series_metrics(
                database, feature, target, config
            )
        else:
            yearly, quantile, metrics = _cross_sectional_metrics(
                database, feature, target, config
            )
        if not metrics:
            continue

        if not yearly.empty:
            yearly = yearly.copy()
            if "date" in yearly.columns:
                yearly["year"] = pd.to_datetime(yearly["date"]).dt.year
                yearly = yearly.groupby("year", as_index=False)[["ic", "pearson"]].mean()
            yearly.insert(0, "target", target)
            yearly.insert(0, "feature", feature)
            yearly_rows.append(yearly)

        if not quantile.empty:
            aggregate = quantile.groupby("quantile", as_index=False)["return"].mean()
            aggregate.insert(0, "target", target)
            aggregate.insert(0, "feature", feature)
            quantile_rows.append(aggregate)

        mutual_information = _mutual_information(
            database[feature],
            database[target],
            config,
        )
        yearly_ic = yearly["ic"].dropna() if not yearly.empty else pd.Series(dtype=float)
        sign_stability = (
            float((np.sign(yearly_ic) == np.sign(metrics["ic"])).mean())
            if not yearly_ic.empty
            else 0.0
        )
        validation_rows.append(
            {
                "feature": feature,
                "group": feature_row.group,
                "validation_scope": feature_row.validation_scope,
                "target": target,
                **metrics,
                "mutual_information": mutual_information,
                "sign_stability": sign_stability,
            }
        )

    validation = pd.DataFrame(validation_rows)
    if validation.empty:
        return validation, pd.DataFrame(), pd.DataFrame()

    for metric in ("ic", "mutual_information", "hit_improvement", "quantile_spread"):
        values = validation[metric].abs() if metric == "ic" else validation[metric]
        validation[f"{metric}_percentile"] = values.rank(pct=True, method="average")
    validation["feature_importance"] = 25.0 * (
        validation["ic_percentile"]
        + validation["mutual_information_percentile"]
        + validation["hit_improvement_percentile"]
        + validation["quantile_spread_percentile"]
    )
    validation["passes_thresholds"] = (
        (validation["ic"].abs() >= config.ic_threshold)
        & (validation["sign_stability"] >= config.sign_stability_threshold)
        & (validation["hit_improvement"] >= config.hit_improvement_threshold)
    )
    validation = validation.sort_values(
        ["passes_thresholds", "feature_importance", "ic"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
    validation.insert(0, "rank", validation.index + 1)
    yearly_all = pd.concat(yearly_rows, ignore_index=True) if yearly_rows else pd.DataFrame()
    quantile_all = (
        pd.concat(quantile_rows, ignore_index=True) if quantile_rows else pd.DataFrame()
    )
    return validation, yearly_all, quantile_all


def remove_correlated_features(
    database: pd.DataFrame,
    validation: pd.DataFrame,
    config: FeatureResearchConfig,
) -> tuple[list[str], pd.DataFrame]:
    candidates = validation[validation["passes_thresholds"]].sort_values(
        "feature_importance", ascending=False
    )
    if candidates.empty:
        return [], pd.DataFrame(
            columns=["removed_feature", "kept_feature", "correlation", "reason"]
        )
    feature_names = candidates["feature"].tolist()
    sample = database[feature_names].replace([np.inf, -np.inf], np.nan)
    if len(sample) > config.mutual_information_sample:
        sample = sample.sample(
            config.mutual_information_sample,
            random_state=config.random_seed,
        )
    correlations = sample.rank().corr().abs()

    selected: list[str] = []
    removals: list[dict[str, object]] = []
    for feature in feature_names:
        conflict = next(
            (
                kept
                for kept in selected
                if pd.notna(correlations.loc[feature, kept])
                and correlations.loc[feature, kept] >= config.correlation_threshold
            ),
            None,
        )
        if conflict is None:
            selected.append(feature)
        else:
            removals.append(
                {
                    "removed_feature": feature,
                    "kept_feature": conflict,
                    "correlation": float(correlations.loc[feature, conflict]),
                    "reason": f"abs_spearman>={config.correlation_threshold:.2f}",
                }
            )
    return selected, pd.DataFrame(removals)
