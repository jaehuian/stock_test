"""Weekly rebalanced stock portfolio backtester."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from stock_strategy_research.config import StockResearchConfig
from stock_strategy_research.data import StockData
from stock_strategy_research.indicators import calculate_adx, prepare_stock_indicators
from stock_strategy_research.strategies import SCORE_COLUMNS, add_strategy_scores


@dataclass
class Position:
    symbol: str
    name: str
    entry_date: pd.Timestamp
    entry_price: float
    shares: float
    entry_value: float
    highest_close: float
    stop_price: float | None = None


def prepare_stock_frames(stocks: dict[str, StockData], config: StockResearchConfig) -> dict[str, pd.DataFrame]:
    frames = {}
    start = pd.to_datetime(config.start_date)
    end = pd.to_datetime(config.end_date) if config.end_date else None

    for symbol, stock in stocks.items():
        df = prepare_stock_indicators(stock.prices, config.atr_period, config.pivot_length)
        df = add_strategy_scores(df, config.atr_breakout_k)
        df["symbol"] = symbol
        df["name"] = stock.name
        df = df[df.index >= start]
        if end is not None:
            df = df[df.index <= end]
        if not df.empty:
            frames[symbol] = df
    return frames


def build_daily_ranking(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for symbol, df in frames.items():
        columns = [
            "symbol",
            "name",
            "close",
            "trading_value_ma_20",
            "stock_ema200_atr_breakout_score",
            "inflection_turning_point_score",
            "hybrid_inflection_atr_score",
        ]
        rows.append(df[columns].reset_index(names="date"))
    if not rows:
        return pd.DataFrame()
    return pd.concat(rows, ignore_index=True)


def _select_symbols(
    daily_ranking: pd.DataFrame,
    date: pd.Timestamp,
    strategy_name: str,
    config: StockResearchConfig,
) -> list[str]:
    score_column = SCORE_COLUMNS[strategy_name]
    candidates = daily_ranking[daily_ranking["date"] == date].copy()
    if candidates.empty:
        return []

    if strategy_name == "hybrid_inflection_atr":
        candidates = candidates[candidates["trading_value_ma_20"] >= config.min_avg_trading_value]
        atr_score_column = config.atr_score_column
        if atr_score_column not in candidates.columns:
            raise ValueError(f"ATR 점수 컬럼이 없습니다: {atr_score_column}")

        if config.selection_mode == "trading_value":
            ranked = candidates.sort_values("trading_value_ma_20", ascending=False).head(config.top_rank_count)
            return ranked.head(config.max_positions)["symbol"].tolist()

        inflection_pool = candidates[candidates["inflection_turning_point_score"] >= config.min_score]
        if config.selection_mode == "pure_inflection":
            ranked = inflection_pool.sort_values("inflection_turning_point_score", ascending=False).head(
                config.top_rank_count
            )
            return ranked.head(config.max_positions)["symbol"].tolist()

        if config.selection_mode == "inflection_plus_atr":
            ranked = inflection_pool.assign(
                combined_score=inflection_pool["inflection_turning_point_score"]
                + inflection_pool[atr_score_column]
            )
            ranked = ranked.sort_values(
                ["combined_score", "inflection_turning_point_score", atr_score_column],
                ascending=False,
            ).head(config.top_rank_count)
            return ranked.head(config.max_positions)["symbol"].tolist()

        if config.selection_mode == "atr_only":
            atr_pool = candidates[candidates[atr_score_column] >= config.min_score]
            ranked = atr_pool.sort_values(atr_score_column, ascending=False).head(config.top_rank_count)
            return ranked.head(config.max_positions)["symbol"].tolist()

        inflection_pool = inflection_pool.sort_values("inflection_turning_point_score", ascending=False).head(
            config.top_rank_count
        )
        atr_confirmed = inflection_pool[inflection_pool[atr_score_column] > 0]
        atr_confirmed = atr_confirmed.sort_values(
            ["inflection_turning_point_score", atr_score_column],
            ascending=False,
        )
        return atr_confirmed.head(config.max_positions)["symbol"].tolist()

    candidates = candidates[
        (candidates["trading_value_ma_20"] >= config.min_avg_trading_value)
        & (candidates[score_column] >= config.min_score)
    ]
    candidates = candidates.sort_values(score_column, ascending=False).head(config.top_rank_count)
    return candidates.head(config.max_positions)["symbol"].tolist()


def _close_trade(
    position: Position,
    exit_date: pd.Timestamp,
    exit_price: float,
    strategy_name: str,
    reason: str,
    sell_cost_rate: float,
) -> dict[str, object]:
    gross_exit_value = position.shares * exit_price
    exit_cost = gross_exit_value * sell_cost_rate
    net_exit_value = gross_exit_value - exit_cost
    profit = net_exit_value - position.entry_value
    gross_return = net_exit_value / position.entry_value - 1 if position.entry_value else 0.0
    return {
        "strategy_name": strategy_name,
        "symbol": position.symbol,
        "name": position.name,
        "entry_date": position.entry_date,
        "exit_date": exit_date,
        "entry_price": position.entry_price,
        "exit_price": exit_price,
        "shares": position.shares,
        "entry_value": position.entry_value,
        "exit_value": net_exit_value,
        "final_stop": position.stop_price,
        "profit": profit,
        "return": gross_return,
        "holding_days": (exit_date - position.entry_date).days,
        "exit_reason": reason,
    }


def _get_close_on_or_before(data: pd.DataFrame, date: pd.Timestamp) -> float | None:
    """Return the close at date, or the latest available close before date."""
    if data.empty:
        return None
    if date in data.index:
        return float(data.loc[date, "close"])

    previous_idx = data.index.searchsorted(date, side="right") - 1
    if previous_idx < 0:
        return None
    return float(data.iloc[previous_idx]["close"])


def _get_execution_price(data: pd.DataFrame, date: pd.Timestamp, column: str) -> float | None:
    if date not in data.index or column not in data.columns:
        return None
    price = data.loc[date, column]
    if pd.isna(price) or float(price) <= 0:
        return None
    return float(price)


def _portfolio_equity_at_open(
    cash: float,
    positions: dict[str, Position],
    frames: dict[str, pd.DataFrame],
    date: pd.Timestamp,
) -> float:
    equity = cash
    for symbol, position in positions.items():
        price = _get_execution_price(frames[symbol], date, "open")
        if price is None:
            price = _get_close_on_or_before(frames[symbol], date - pd.Timedelta(days=1))
        if price is not None:
            equity += position.shares * price
    return equity


def add_market_volatility_columns(market: pd.DataFrame) -> pd.DataFrame:
    if "market_adx14" in market.columns:
        return market
    close = market["market_proxy"].astype(float)
    true_range = close.diff().abs()
    market["market_atr20"] = true_range.rolling(20).mean()
    market["market_atr_ratio"] = market["market_atr20"] / close.replace(0, pd.NA)

    std20 = close.rolling(20).std()
    market["market_bb_width"] = (4 * std20) / close.replace(0, pd.NA)

    ohlc = pd.DataFrame(
        {
            "high": close.rolling(2).max(),
            "low": close.rolling(2).min(),
            "close": close,
        },
        index=market.index,
    )
    market["market_adx14"] = calculate_adx(ohlc, 14).to_numpy()
    return market


# Backward-compatible alias for older runners.
_add_market_volatility_columns = add_market_volatility_columns


def build_market_filter(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Build an equal-weighted market proxy and reusable regime filter inputs."""
    normalized_series = []
    for symbol, data in frames.items():
        close = data["close"].dropna()
        if close.empty:
            continue
        normalized_series.append((close / close.iloc[0]).rename(symbol))
    if not normalized_series:
        return pd.DataFrame(columns=["date", "market_proxy", "market_ma20", "market_ma60", "market_filter_on"])

    proxy = pd.concat(normalized_series, axis=1).mean(axis=1).sort_index()
    market = pd.DataFrame({"date": proxy.index, "market_proxy": proxy.values})
    market["market_ma20"] = market["market_proxy"].rolling(20).mean()
    market["market_ma60"] = market["market_proxy"].rolling(60).mean()
    market["market_ema200"] = market["market_proxy"].ewm(span=200, adjust=False).mean()
    market = _add_market_volatility_columns(market)
    market["market_filter_on"] = _market_filter_signal(market, "current")
    return market


def _composite_market_filter_signal(market: pd.DataFrame, mode: str) -> pd.Series | None:
    if not any(token in mode for token in ("adx_", "bb_", "atr_")):
        return None
    market = _add_market_volatility_columns(market)
    conditions: list[pd.Series] = []
    tokens = mode.split("_")
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "ema200":
            conditions.append(market["market_proxy"] > market["market_ema200"])
            index += 1
            continue
        if token == "adx" and index + 1 < len(tokens):
            conditions.append(market["market_adx14"] > float(tokens[index + 1]))
            index += 2
            continue
        if token == "bb" and index + 1 < len(tokens):
            conditions.append(market["market_bb_width"] > float(tokens[index + 1]))
            index += 2
            continue
        if token == "atr" and index + 1 < len(tokens):
            conditions.append(market["market_atr_ratio"] > float(tokens[index + 1]))
            index += 2
            continue
        index += 1
    if not conditions:
        return None
    signal = conditions[0]
    for condition in conditions[1:]:
        signal = signal & condition
    return signal.fillna(False)


def _market_filter_signal(market: pd.DataFrame, mode: str) -> pd.Series:
    composite = _composite_market_filter_signal(market, mode)
    if composite is not None:
        return composite
    if mode.startswith("ema") and mode[3:].isdigit():
        column = f"market_{mode}"
        if column not in market.columns:
            period = int(mode[3:])
            market[column] = market["market_proxy"].ewm(span=period, adjust=False).mean()
        return market["market_proxy"] > market[column]
    if mode.startswith("breadth_"):
        threshold = float(mode.split("_", 1)[1]) / 100.0
        if "trend_up_ratio" not in market.columns:
            raise ValueError("breadth 필터에는 trend_up_ratio 컬럼이 필요합니다.")
        return (market["market_proxy"] > market["market_ema200"]) & (market["trend_up_ratio"] > threshold)
    if mode == "current":
        return (
            (market["market_proxy"] > market["market_ma20"])
            & (market["market_ma20"] > market["market_ma60"])
            & (market["market_proxy"] > market["market_ema200"])
        )
    if mode == "ma20_ma60":
        return (market["market_proxy"] > market["market_ma20"]) & (market["market_ma20"] > market["market_ma60"])
    if mode == "ema200":
        return market["market_proxy"] > market["market_ema200"]
    if mode == "ma60":
        return market["market_proxy"] > market["market_ma60"]
    if mode == "none":
        return pd.Series(True, index=market.index)
    raise ValueError(f"지원하지 않는 market_filter_mode: {mode}")


def _is_market_filter_on(
    market_filter: pd.DataFrame | None,
    date: pd.Timestamp,
    enabled: bool,
    mode: str = "current",
) -> bool:
    if not enabled or market_filter is None or market_filter.empty:
        return True
    market = market_filter.copy()
    market["market_filter_on"] = _market_filter_signal(market, mode)
    market = market.set_index("date")
    if date not in market.index:
        previous_idx = market.index.searchsorted(date, side="right") - 1
        if previous_idx < 0:
            return False
        return bool(market.iloc[previous_idx]["market_filter_on"])
    return bool(market.loc[date, "market_filter_on"])


def _portfolio_equity(cash: float, positions: dict[str, Position], frames: dict[str, pd.DataFrame], date: pd.Timestamp) -> float:
    equity = cash
    for symbol, position in positions.items():
        close = _get_close_on_or_before(frames[symbol], date)
        if close is not None:
            equity += position.shares * close
    return equity


def _should_rebalance(
    date: pd.Timestamp,
    last_rebalance_date: pd.Timestamp | None,
    config: StockResearchConfig,
    has_positions: bool,
) -> bool:
    if not has_positions:
        return True
    if config.rebalance_mode == "monthly":
        if last_rebalance_date is None:
            return True
        return (date.year, date.month) != (last_rebalance_date.year, last_rebalance_date.month)
    interval_elapsed = (
        last_rebalance_date is None
        or (date - last_rebalance_date).days >= max(config.rebalance_interval_days, 1)
    )
    return date.weekday() == config.rebalance_weekday and interval_elapsed


def _close_all_positions(
    positions: dict[str, Position],
    date: pd.Timestamp,
    frames: dict[str, pd.DataFrame],
    strategy_name: str,
    reason: str,
    cost_rate: float,
) -> tuple[float, list[dict[str, object]]]:
    cash_delta = 0.0
    trades: list[dict[str, object]] = []
    for symbol in list(positions):
        close = _get_close_on_or_before(frames[symbol], date)
        if close is None:
            continue
        trade = _close_trade(positions[symbol], date, close, strategy_name, reason, cost_rate)
        cash_delta += float(trade["exit_value"])
        trades.append(trade)
        positions.pop(symbol)
    return cash_delta, trades


def run_portfolio_backtest(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    strategy_name: str,
    config: StockResearchConfig,
    market_filter: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if strategy_name not in SCORE_COLUMNS:
        raise ValueError(f"지원하지 않는 strategy_name: {strategy_name}")
    if config.rebalance_execution not in {"close", "next_open"}:
        raise ValueError(f"지원하지 않는 rebalance_execution: {config.rebalance_execution}")
    if config.rebalance_execution == "next_open":
        missing_open = [symbol for symbol, frame in frames.items() if "open" not in frame.columns]
        if missing_open:
            raise ValueError("next_open 체결에는 모든 종목 frame의 open 컬럼이 필요합니다.")

    dates = sorted({date for df in frames.values() for date in df.index})
    cash = config.initial_balance
    positions: dict[str, Position] = {}
    last_rebalance_date: pd.Timestamp | None = None
    equity_rows = []
    holding_rows = []
    rebalance_rows = []
    trade_rows = []
    buy_cost_rate = config.fee_rate + config.slippage_rate
    sell_cost_rate = config.fee_rate + config.slippage_rate + config.transaction_tax_rate
    pending_rebalance: tuple[pd.Timestamp, list[str], bool] | None = None

    for date in dates:
        if config.rebalance_execution == "next_open" and pending_rebalance is not None:
            signal_date, target_symbols, signal_market_on = pending_rebalance
            target_set = set(target_symbols)
            current_set = set(positions)

            for symbol in sorted(current_set - target_set):
                open_price = _get_execution_price(frames[symbol], date, "open")
                if open_price is None:
                    continue
                trade = _close_trade(
                    positions[symbol],
                    date,
                    open_price,
                    strategy_name,
                    "rebalance",
                    sell_cost_rate,
                )
                cash += float(trade["exit_value"])
                trade_rows.append(trade)
                positions.pop(symbol)

            total_equity = _portfolio_equity_at_open(cash, positions, frames, date)
            target_position_value = total_equity / max(config.max_positions, 1)
            for symbol in target_symbols:
                if symbol in positions:
                    continue
                open_price = _get_execution_price(frames[symbol], date, "open")
                if open_price is None:
                    continue
                allocation = min(cash, target_position_value)
                if allocation <= 0:
                    continue
                entry_cost = allocation * buy_cost_rate
                entry_value = allocation - entry_cost
                shares = entry_value / open_price
                cash -= allocation
                row = frames[symbol].loc[date]
                positions[symbol] = Position(
                    symbol=symbol,
                    name=str(row["name"]),
                    entry_date=date,
                    entry_price=open_price,
                    shares=shares,
                    entry_value=entry_value,
                    highest_close=open_price,
                )

            turnover_count = len(current_set.symmetric_difference(set(positions)))
            rebalance_rows.append(
                {
                    "strategy_name": strategy_name,
                    "date": signal_date,
                    "execution_date": date,
                    "execution_price": "open",
                    "selected_symbols": ",".join(target_symbols),
                    "holding_symbols": ",".join(positions),
                    "turnover_count": turnover_count,
                    "market_filter_on": signal_market_on,
                    "cash_after_rebalance": cash,
                    "equity_after_rebalance": _portfolio_equity(cash, positions, frames, date),
                }
            )
            pending_rebalance = None

        stopped_symbols = []
        for symbol, position in list(positions.items()):
            df = frames[symbol]
            if date not in df.index:
                continue
            row = df.loc[date]
            close = float(row["close"])
            position.highest_close = max(position.highest_close, close)
            if strategy_name == "stock_ema200_atr_breakout":
                new_pivot_low = row.get("confirmed_pivot_low")
                if pd.notna(new_pivot_low) and (position.stop_price is None or new_pivot_low > position.stop_price):
                    position.stop_price = float(new_pivot_low)
                stop_price = position.stop_price or position.entry_price * (1 - config.stop_loss)
                trailing_price = stop_price
            else:
                stop_price = position.entry_price * (1 - config.stop_loss)
                trailing_price = position.highest_close * (1 - config.trailing_stop)
            if close <= stop_price or close <= trailing_price:
                reason = "atr_or_pivot_stop" if strategy_name == "stock_ema200_atr_breakout" else "stop_loss"
                if strategy_name != "stock_ema200_atr_breakout" and close > stop_price:
                    reason = "trailing_stop"
                trade = _close_trade(position, date, close, strategy_name, reason, sell_cost_rate)
                cash += float(trade["exit_value"])
                trade_rows.append(trade)
                stopped_symbols.append(symbol)

        for symbol in stopped_symbols:
            positions.pop(symbol, None)

        market_on = _is_market_filter_on(
            market_filter,
            date,
            config.market_filter_enabled,
            config.market_filter_mode,
        )
        if config.market_filter_enabled and not market_on and positions:
            added_cash, filter_trades = _close_all_positions(
                positions,
                date,
                frames,
                strategy_name,
                "market_filter",
                sell_cost_rate,
            )
            cash += added_cash
            trade_rows.extend(filter_trades)

        should_rebalance = _should_rebalance(date, last_rebalance_date, config, bool(positions))
        if should_rebalance:
            target_symbols = _select_symbols(daily_ranking, date, strategy_name, config) if market_on else []
            if config.rebalance_execution == "next_open":
                pending_rebalance = (date, target_symbols, market_on)
                last_rebalance_date = date
                equity = _portfolio_equity(cash, positions, frames, date)
                holding_rows.append(
                    {
                        "strategy_name": strategy_name,
                        "date": date,
                        "holding_count": len(positions),
                        "holding_symbols": ",".join(positions),
                        "cash": cash,
                        "cash_ratio": cash / equity if equity else 0.0,
                    }
                )
                equity_rows.append({"strategy_name": strategy_name, "date": date, "equity": equity})
                continue

            target_set = set(target_symbols)
            current_set = set(positions)

            for symbol in sorted(current_set - target_set):
                close = _get_close_on_or_before(frames[symbol], date)
                if close is None:
                    continue
                trade = _close_trade(positions[symbol], date, close, strategy_name, "rebalance", sell_cost_rate)
                cash += float(trade["exit_value"])
                trade_rows.append(trade)
                positions.pop(symbol)

            total_equity = _portfolio_equity(cash, positions, frames, date)
            target_position_value = total_equity / max(config.max_positions, 1)
            for symbol in target_symbols:
                if symbol in positions or date not in frames[symbol].index:
                    continue
                row = frames[symbol].loc[date]
                entry_price = float(row["close"])
                allocation = min(cash, target_position_value)
                if allocation <= 0 or entry_price <= 0:
                    continue
                entry_cost = allocation * buy_cost_rate
                entry_value = allocation - entry_cost
                shares = entry_value / entry_price
                cash -= allocation
                stop_price = None
                if strategy_name == "stock_ema200_atr_breakout" and pd.notna(row.get("atr")):
                    stop_price = entry_price - (float(row["atr"]) * config.atr_stop_multiplier)
                positions[symbol] = Position(
                    symbol=symbol,
                    name=str(row["name"]),
                    entry_date=date,
                    entry_price=entry_price,
                    shares=shares,
                    entry_value=entry_value,
                    highest_close=entry_price,
                    stop_price=stop_price,
                )

            turnover_count = len(current_set.symmetric_difference(set(positions)))

            rebalance_rows.append(
                {
                    "strategy_name": strategy_name,
                    "date": date,
                    "selected_symbols": ",".join(target_symbols),
                    "holding_symbols": ",".join(positions),
                    "turnover_count": turnover_count,
                    "market_filter_on": market_on,
                    "cash_after_rebalance": cash,
                    "equity_after_rebalance": _portfolio_equity(cash, positions, frames, date),
                }
            )
            last_rebalance_date = date

        equity = _portfolio_equity(cash, positions, frames, date)
        holding_rows.append(
            {
                "strategy_name": strategy_name,
                "date": date,
                "holding_count": len(positions),
                "holding_symbols": ",".join(positions),
                "cash": cash,
                "cash_ratio": cash / equity if equity else 0.0,
            }
        )
        equity_rows.append({"strategy_name": strategy_name, "date": date, "equity": equity})

    if dates:
        final_date = dates[-1]
        for symbol, position in list(positions.items()):
            final_close = _get_close_on_or_before(frames[symbol], final_date)
            if final_close is not None:
                trade = _close_trade(position, final_date, final_close, strategy_name, "end_of_data", sell_cost_rate)
                cash += float(trade["exit_value"])
                trade_rows.append(trade)
        if equity_rows:
            equity_rows[-1]["equity"] = cash

    return (
        pd.DataFrame(equity_rows),
        pd.DataFrame(trade_rows),
        pd.DataFrame(holding_rows),
        pd.DataFrame(rebalance_rows),
    )

