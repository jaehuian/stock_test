"""Portfolio performance metrics for stock strategy comparison."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def profit_factor(profits: pd.Series) -> float:
    gross_profit = profits[profits > 0].sum()
    gross_loss = abs(profits[profits < 0].sum())
    if gross_loss == 0:
        return math.inf if gross_profit > 0 else 0.0
    return float(gross_profit / gross_loss)


def calculate_summary(
    strategy_name: str,
    equity_curve: pd.DataFrame,
    trades: pd.DataFrame,
    initial_balance: float,
) -> dict[str, float | str | int]:
    if equity_curve.empty:
        return {
            "strategy_name": strategy_name,
            "total_return": 0.0,
            "cagr": 0.0,
            "max_drawdown": 0.0,
            "sharpe": 0.0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "trade_count": 0,
            "final_equity": initial_balance,
        }

    equity = equity_curve["equity"].astype(float)
    final_equity = float(equity.iloc[-1])
    total_return = final_equity / initial_balance - 1

    start = pd.to_datetime(equity_curve["date"].iloc[0])
    end = pd.to_datetime(equity_curve["date"].iloc[-1])
    years = max((end - start).days / 365.25, 1 / 365.25)
    cagr = (final_equity / initial_balance) ** (1 / years) - 1

    drawdown = equity / equity.cummax() - 1
    max_drawdown = abs(float(drawdown.min())) if not drawdown.empty else 0.0

    returns = equity.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    sharpe = 0.0
    if not returns.empty and returns.std(ddof=0) > 0:
        sharpe = float((returns.mean() / returns.std(ddof=0)) * math.sqrt(252))

    if trades.empty:
        win_rate = 0.0
        pf = 0.0
        trade_count = 0
    else:
        profits = trades["profit"].astype(float)
        trade_count = len(trades)
        win_rate = float((profits > 0).sum() / trade_count)
        pf = profit_factor(profits)

    return {
        "strategy_name": strategy_name,
        "total_return": total_return,
        "cagr": cagr,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
        "win_rate": win_rate,
        "profit_factor": pf,
        "trade_count": trade_count,
        "final_equity": final_equity,
    }


def calculate_yearly_summary(strategy_name: str, equity_curve: pd.DataFrame) -> pd.DataFrame:
    columns = ["strategy_name", "year", "year_return", "max_drawdown", "start_equity", "end_equity"]
    if equity_curve.empty:
        return pd.DataFrame(columns=columns)

    equity = equity_curve.copy()
    equity["date"] = pd.to_datetime(equity["date"])
    equity["year"] = equity["date"].dt.year

    rows = []
    for year, year_equity in equity.groupby("year", sort=True):
        year_equity = year_equity.sort_values("date")
        start_equity = float(year_equity["equity"].iloc[0])
        end_equity = float(year_equity["equity"].iloc[-1])
        drawdown = year_equity["equity"] / year_equity["equity"].cummax() - 1
        rows.append(
            {
                "strategy_name": strategy_name,
                "year": int(year),
                "year_return": end_equity / start_equity - 1 if start_equity else 0.0,
                "max_drawdown": abs(float(drawdown.min())) if not drawdown.empty else 0.0,
                "start_equity": start_equity,
                "end_equity": end_equity,
            }
        )
    return pd.DataFrame(rows, columns=columns)


def rank_summary(summary: pd.DataFrame) -> pd.DataFrame:
    if summary.empty:
        return summary
    ranked = summary.copy()
    ranked["profit_factor_rank_value"] = ranked["profit_factor"].replace(math.inf, 1e12)
    ranked.sort_values(
        by=["cagr", "max_drawdown", "sharpe", "profit_factor_rank_value"],
        ascending=[False, True, False, False],
        inplace=True,
    )
    ranked.drop(columns=["profit_factor_rank_value"], inplace=True)
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked

