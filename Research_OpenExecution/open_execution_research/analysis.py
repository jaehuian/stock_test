"""시가 갭, 체결 손실 원인, 전략 안정성 분석."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from open_execution_research.config import ResearchSettings


def build_entry_gap_events(
    case_name: str,
    trades: pd.DataFrame,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    settings: ResearchSettings,
) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()

    calendar = pd.DatetimeIndex(sorted(daily_ranking["date"].unique()))
    lookup = daily_ranking.set_index(["date", "symbol"])
    sell_cost_rate = (
        settings.fee_rate + settings.transaction_tax_rate + settings.slippage_rate
    )
    rows: list[dict[str, object]] = []

    normalized_trades = trades.rename(columns={"return": "realized_return"})
    for trade in normalized_trades.itertuples(index=False):
        symbol = str(trade.symbol).zfill(6)
        entry_date = pd.Timestamp(trade.entry_date)
        calendar_position = calendar.searchsorted(entry_date, side="left") - 1
        if calendar_position < 0:
            continue
        signal_date = pd.Timestamp(calendar[calendar_position])
        key = (signal_date, symbol)
        if key not in lookup.index:
            continue
        signal = lookup.loc[key]
        if isinstance(signal, pd.DataFrame):
            signal = signal.iloc[-1]

        signal_close = float(signal["close"])
        entry_open = float(trade.entry_price)
        gap = entry_open / signal_close - 1.0
        actual_return = float(trade.realized_return)
        hypothetical_close_return = (
            float(trade.exit_price) * (1.0 - sell_cost_rate) / signal_close - 1.0
        )
        ema20 = float(signal["signal_ema20"]) if pd.notna(signal["signal_ema20"]) else np.nan
        ema200 = (
            float(signal["signal_ema200"])
            if pd.notna(signal["signal_ema200"])
            else np.nan
        )

        rows.append(
            {
                "case": case_name,
                "symbol": symbol,
                "name": trade.name,
                "signal_date": signal_date,
                "entry_date": entry_date,
                "exit_date": pd.Timestamp(trade.exit_date),
                "signal_close": signal_close,
                "entry_open": entry_open,
                "entry_gap": gap,
                "absolute_gap": abs(gap),
                "gap_direction": "up" if gap > 0 else "down" if gap < 0 else "flat",
                "gap_event_1pct": abs(gap) >= settings.gap_event_threshold,
                "atr_confirmed_at_signal": float(
                    signal["stock_ema200_atr_breakout_score"]
                )
                > 0,
                "opening_above_signal_ema20": bool(
                    pd.notna(ema20) and entry_open > ema20
                ),
                "opening_above_signal_ema200": bool(
                    pd.notna(ema200) and entry_open > ema200
                ),
                "trade_return": actual_return,
                "trade_won": actual_return > 0,
                "trade_lost": actual_return < 0,
                "hypothetical_close_entry_return": hypothetical_close_return,
                "gap_return_drag": actual_return - hypothetical_close_return,
                "holding_days": int(trade.holding_days),
                "exit_reason": trade.exit_reason,
            }
        )
    return pd.DataFrame(rows)


def _safe_mean(values: pd.Series) -> float:
    numeric = pd.to_numeric(values, errors="coerce").dropna()
    return float(numeric.mean()) if not numeric.empty else 0.0


def summarize_gap_events(case_name: str, events: pd.DataFrame) -> dict[str, object]:
    if events.empty:
        return {"case": case_name, "entry_count": 0}

    up = events[events["entry_gap"] > 0]
    down = events[events["entry_gap"] < 0]
    gap_events = events[events["gap_event_1pct"]]
    ema20_above = events[events["opening_above_signal_ema20"]]
    ema20_below = events[~events["opening_above_signal_ema20"]]
    atr_events = events[events["atr_confirmed_at_signal"]]

    correlation = events["entry_gap"].corr(events["trade_return"])
    return {
        "case": case_name,
        "entry_count": int(len(events)),
        "average_gap": _safe_mean(events["entry_gap"]),
        "average_absolute_gap": _safe_mean(events["absolute_gap"]),
        "maximum_gap_up": float(events["entry_gap"].max()),
        "maximum_gap_down": float(events["entry_gap"].min()),
        "gap_up_average": _safe_mean(up["entry_gap"]),
        "gap_down_average": _safe_mean(down["entry_gap"]),
        "gap_up_frequency": float((events["entry_gap"] > 0).mean()),
        "gap_down_frequency": float((events["entry_gap"] < 0).mean()),
        "gap_event_1pct_frequency": float(events["gap_event_1pct"].mean()),
        "post_gap_average_return": _safe_mean(gap_events["trade_return"]),
        "post_gap_win_rate": _safe_mean(gap_events["trade_won"]),
        "post_gap_loss_rate": _safe_mean(gap_events["trade_lost"]),
        "gap_up_post_return": _safe_mean(up["trade_return"]),
        "gap_down_post_return": _safe_mean(down["trade_return"]),
        "gap_return_correlation": float(correlation)
        if pd.notna(correlation)
        else 0.0,
        "average_gap_return_drag": _safe_mean(events["gap_return_drag"]),
        "atr_confirmed_average_gap": _safe_mean(atr_events["entry_gap"]),
        "opening_above_ema20_frequency": float(
            events["opening_above_signal_ema20"].mean()
        ),
        "opening_above_ema20_return": _safe_mean(ema20_above["trade_return"]),
        "opening_below_ema20_return": _safe_mean(ema20_below["trade_return"]),
        "opening_above_ema200_frequency": float(
            events["opening_above_signal_ema200"].mean()
        ),
    }


def rank_open_strategies(
    results: pd.DataFrame,
    settings: ResearchSettings,
) -> pd.DataFrame:
    ranked = results.copy()
    ranked["cagr_percentile"] = ranked["cagr"].rank(pct=True, method="average")
    ranked["sharpe_percentile"] = ranked["sharpe"].rank(
        pct=True, method="average"
    )
    ranked["mdd_percentile"] = ranked["max_drawdown"].rank(
        pct=True,
        method="average",
        ascending=False,
    )
    ranked["pf_percentile"] = ranked["profit_factor"].rank(
        pct=True, method="average"
    )
    ranked["robustness_score"] = 25.0 * (
        ranked["cagr_percentile"]
        + ranked["sharpe_percentile"]
        + ranked["mdd_percentile"]
        + ranked["pf_percentile"]
    )
    ranked["meets_cagr_target"] = ranked["cagr"] >= settings.target_cagr
    ranked["meets_mdd_target"] = (
        ranked["max_drawdown"] <= settings.target_max_drawdown
    )
    ranked["meets_sharpe_target"] = ranked["sharpe"] >= settings.target_sharpe
    ranked["meets_all_targets"] = (
        ranked["meets_cagr_target"]
        & ranked["meets_mdd_target"]
        & ranked["meets_sharpe_target"]
    )
    ranked = ranked.sort_values(
        ["robustness_score", "max_drawdown", "cagr"],
        ascending=[False, True, False],
    ).reset_index(drop=True)
    ranked.insert(0, "rank", ranked.index + 1)
    return ranked


def finite_or_zero(value: float) -> float:
    return float(value) if math.isfinite(float(value)) else 0.0
