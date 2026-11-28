"""Walk-forward: would choosing by the past have worked in the year after?

For every year Y the choice is made ONLY from the K years before Y and then judged on Y itself;
the out-of-sample years are joined. This is the honest version of "pick what tested well".
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from . import strategy_test as st

NS_YEAR = 'entry_ns'


def year_of(entry_ns) -> np.ndarray:
    return pd.to_datetime(np.asarray(entry_ns, dtype='int64'), utc=True).year.to_numpy()


def long_table(trades: pd.DataFrame) -> pd.DataFrame:
    """One row per kept trade and configuration: strategy, symbol, session, variant (a/b), mtf filter, year, r."""
    parts = []
    for variant in ('a', 'b'):
        for mtf in (False, True):
            base = trades[trades['mtf_ok']] if mtf else trades
            kept = st.without_overlap(base, variant)
            if kept.empty: continue
            parts.append(pd.DataFrame({'strategy': kept['strategy'].to_numpy(), 'symbol': kept['symbol'].to_numpy(),
                                       'session': kept['session'].to_numpy(), 'variant': variant, 'mtf': mtf,
                                       'year': year_of(kept['entry_ns']), 'r': kept[f'{variant}_net_r'].to_numpy(dtype=float)}))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=['strategy', 'symbol', 'session', 'variant', 'mtf', 'year', 'r'])


def select(insample: pd.DataFrame, min_trades: int = 60, max_chance: float = 0.20) -> dict:
    """Best configuration per strategy x symbol x session from the in-sample years, kept only when
    it was positive, had enough trades and was not likely luck."""
    chosen = {}
    for (strategy, symbol, session), frame in insample.groupby(['strategy', 'symbol', 'session']):
        best = None
        for (variant, mtf), part in frame.groupby(['variant', 'mtf']):
            r = part['r'].to_numpy()
            if len(r) < min_trades: continue
            conf = st.confidence(r); mean = float(r.mean())
            if mean <= 0 or conf['p_not_positive'] is None or conf['p_not_positive'] > max_chance: continue
            if best is None or mean > best['mean']: best = {'variant': variant, 'mtf': bool(mtf), 'mean': mean, 'n': int(len(r)), 'chance': conf['p_not_positive']}
        if best: chosen[(strategy, symbol, session)] = best
    return chosen


def strategy_walk_forward(table: pd.DataFrame, lookback_years: int = 3, min_trades: int = 60, max_chance: float = 0.20) -> dict:
    years = sorted(int(y) for y in table['year'].unique()) if len(table) else []
    out_years, picks_by_year, all_oos, baseline = [], {}, [], []
    for year in years:
        if year - lookback_years < years[0]: continue
        insample = table[(table['year'] >= year - lookback_years) & (table['year'] < year)]
        chosen = select(insample, min_trades, max_chance)
        oos_parts = []
        for (strategy, symbol, session), cfg in chosen.items():
            mask = ((table['year'] == year) & (table['strategy'] == strategy) & (table['symbol'] == symbol) & (table['session'] == session)
                    & (table['variant'] == cfg['variant']) & (table['mtf'] == cfg['mtf']))
            oos_parts.append(table.loc[mask, 'r'].to_numpy())
        oos = np.concatenate(oos_parts) if oos_parts else np.array([])
        everything = table[(table['year'] == year) & (table['variant'] == 'b') & (~table['mtf'])]['r'].to_numpy()
        all_oos.append(oos); baseline.append(everything)
        m = st.metrics(pd.Series(oos)); b = st.metrics(pd.Series(everything))
        out_years.append({'year': year, 'selected': len(chosen), 'trades': m['trades'], 'total_r': float(oos.sum()) if len(oos) else 0.0,
                          'expectancy_r': m['expectancy_r'], 'ci_low': m['ci_low'], 'ci_high': m['ci_high'],
                          'baseline_trades': b['trades'], 'baseline_expectancy_r': b['expectancy_r']})
        picks_by_year[year] = sorted(f'{k[0]} · {k[1]} · {k[2]} · {v["variant"].upper()}{" · MTF" if v["mtf"] else ""}' for k, v in chosen.items())
    joined = np.concatenate(all_oos) if all_oos else np.array([]); base = np.concatenate(baseline) if baseline else np.array([])
    # Which picks came back year after year (stable) vs once (likely luck).
    counts = {}
    for picks in picks_by_year.values():
        for p in picks: counts[p] = counts.get(p, 0) + 1
    return {'lookback_years': lookback_years, 'years': out_years, 'total': st.metrics(pd.Series(joined)), 'baseline_total': st.metrics(pd.Series(base)),
            'picks_by_year': {str(k): v for k, v in picks_by_year.items()}, 'pick_counts': dict(sorted(counts.items(), key=lambda kv: -kv[1]))}


def exit_walk_forward(trades: pd.DataFrame, grid: list[tuple], current: tuple, lookback_years: int = 3, min_trades: int = 60) -> list[dict]:
    """Per strategy x symbol: each year the stop/target/time setting that was best in the K years before,
    judged on that year; compared with keeping today's setting. Needs the g{k}_net_r columns."""
    years_all = year_of(trades['entry_ns'])
    trades = trades.assign(_year=years_all)
    cur_k = next((k for k, g in enumerate(grid) if tuple(g) == tuple(current)), None)
    results = []
    for (strategy, symbol), frame in trades.groupby(['strategy', 'symbol']):
        kept = {k: st.without_overlap(frame, f'g{k}') for k in range(len(grid))}
        years = sorted(int(y) for y in frame['_year'].unique())
        oos_wf, oos_cur, choices = [], [], []
        for year in years:
            if year - lookback_years < years[0]: continue
            best_k, best_mean = None, None
            for k, part in kept.items():
                ins = part.loc[(part['_year'] >= year - lookback_years) & (part['_year'] < year), f'g{k}_net_r'].to_numpy(dtype=float)
                if len(ins) < min_trades: continue
                mean = float(ins.mean())
                if best_mean is None or mean > best_mean: best_k, best_mean = k, mean
            if best_k is None: continue
            choices.append(grid[best_k])
            oos_wf.append(kept[best_k].loc[kept[best_k]['_year'] == year, f'g{best_k}_net_r'].to_numpy(dtype=float))
            if cur_k is not None: oos_cur.append(kept[cur_k].loc[kept[cur_k]['_year'] == year, f'g{cur_k}_net_r'].to_numpy(dtype=float))
        if not oos_wf: continue
        wf = st.metrics(pd.Series(np.concatenate(oos_wf))); cur = st.metrics(pd.Series(np.concatenate(oos_cur))) if oos_cur else None
        distinct = len({tuple(c) for c in choices})
        results.append({'strategy': strategy, 'symbol': symbol, 'walk_forward': wf, 'current': cur, 'years': len(choices),
                        'distinct_choices': distinct, 'last_choice': list(choices[-1])})
    return results
