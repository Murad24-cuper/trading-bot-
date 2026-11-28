"""News study (research): parsing, time calibration, surprise without look-ahead, reactions and the trade test."""
import numpy as np
import pandas as pd
import pytest

from src.research import news_study as ns


def test_parse_value_and_effect():
    assert ns.parse_value('263K') == 263000 and ns.parse_value('-0.2%') == -0.2 and ns.parse_value('<0.10%') == 0.10
    assert np.isnan(ns.parse_value('')) and ns.parse_value('1.2B') == 1.2e9
    assert ns.usual_effect("Usual Effect: 'Actual' greater than 'Forecast' is good for currency;") == 1
    assert ns.usual_effect("Usual Effect: 'Actual' less than 'Forecast' is good for currency;") == -1
    assert ns.usual_effect('') == 0


def _cal(times, event='Non-Farm Employment Change', cur='USD'):
    return pd.DataFrame({'time': pd.to_datetime(times, utc=True), 'currency': cur, 'impact': 'high', 'event': event,
                         'actual': 1.0, 'forecast': 0.0, 'previous': 0.0, 'effect': 1})


def test_calibration_fixes_a_daylight_saving_hour():
    # NFP is 08:30 New York: 13:30 UTC in winter, 12:30 UTC in summer. The archive wrote the summer one an hour late.
    winter = ['2015-01-09 13:30', '2015-02-06 13:30']
    summer_wrong = ['2015-07-02 13:30', '2015-08-07 13:30']
    other = _cal(['2015-07-03 14:00'], event='ISM Services PMI')          # not a checked event, same summer period
    cal = pd.concat([_cal(winter + summer_wrong), other], ignore_index=True).sort_values('time').reset_index(drop=True)
    fixed, info = ns.calibrate_times(cal)
    t = fixed.set_index('event')['time']
    nfp = sorted(fixed[fixed['event'].str.startswith('Non')]['time'].dt.strftime('%m-%d %H:%M'))
    assert nfp == ['01-09 13:30', '02-06 13:30', '07-02 12:30', '08-07 12:30']
    assert fixed[fixed['event'] == 'ISM Services PMI']['time'].iloc[0].strftime('%H:%M') == '13:00'
    assert info['shifted_rows'] == 3 and info['on_time_after_fix'] == 1.0


def test_surprise_uses_only_past_releases():
    times = pd.date_range('2010-01-01', periods=12, freq='30D', tz='UTC')
    cal = _cal(times); cal['actual'] = [1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 50, 1.0]; cal['forecast'] = 0.0
    out = ns.add_surprise(cal, min_history=8)
    assert out['z'].iloc[:8].isna().all()
    # the huge 11th surprise is scaled by the std of the 10 before it, not by itself
    assert out['z'].iloc[10] == pytest.approx(50 / np.std([1, -1] * 5, ddof=1))
    assert out['z_good'].iloc[10] > 0


def _prices(jump_at, jump, n=6000, start='2016-03-01 00:00'):
    t = pd.date_range(start, periods=n, freq='min', tz='UTC')
    rng = np.random.default_rng(0); c = 100 + np.cumsum(rng.normal(0, .01, n))
    k = t.get_loc(pd.Timestamp(jump_at, tz='UTC')); c[k:] += jump
    return ns.Prices('GOLD', t.tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64), c, c + .005, c - .005,
                     np.full(n, .02), np.full(n, .1))


def test_reaction_measures_the_move_after_release():
    px = _prices('2016-03-03 13:30', -1.0)
    cal = ns.add_surprise(_cal(['2016-03-03 13:30']))
    rx = ns.reactions(cal, px, {'USD'})
    assert len(rx) == 1 and rx['r15'].iloc[0] == pytest.approx(-10, abs=1.5)      # −1.0 price / 0.1 scale
    assert len(rx['vol'].iloc[0]) == len(ns.BUCKETS)


def test_trade_test_learns_direction_on_train_years():
    rows = []
    rng = np.random.default_rng(1)
    for y in range(2010, 2024):
        for m in range(1, 13):
            z = rng.choice([-2.0, 2.0]); r15 = -0.8 * z + rng.normal(0, .3)          # good USD news → GOLD down
            rows.append({'symbol': 'GOLD', 'event': 'CPI m/m', 'time': pd.Timestamp(f'{y}-{m:02d}-10', tz='UTC'), 'z_good': z,
                         'r1': 0.0, 'r15': r15, 'spread': .01, 'scale': 1.0})
    t = ns.trade_test(pd.DataFrame(rows), 1, 15, 2018)
    assert len(t) == 1 and t['beta_sign'].iloc[0] == -1 and t['mean_net'].iloc[0] > 1 and t['win'].iloc[0] > .9


def test_calibration_fixes_a_half_hour_zone_error():
    # archive clock 30 minutes early all year (wrong zone in the scraper)
    good = ['2016-01-08 13:30', '2016-03-04 13:30', '2016-07-08 12:30', '2016-10-07 12:30']
    shifted = [str(pd.Timestamp(t) - pd.Timedelta(minutes=30)) for t in good]
    fixed, info = ns.calibrate_times(_cal(shifted))
    assert sorted(fixed['time'].dt.strftime('%m-%d %H:%M')) == ['01-08 13:30', '03-04 13:30', '07-08 12:30', '10-07 12:30']
    assert info['raw_offsets_min'] == {'30': 4}


def test_date_only_rows_get_the_release_clock_from_timed_rows(tmp_path):
    rows = ['DateTime,Currency,Impact,Event,Actual,Forecast,Previous,Detail']
    # timed rows (2008-2011): 08:30 New York written in Tehran time; then date-only rows (00:00:00)
    for t in ['2008-01-04T17:00:00+03:30', '2008-07-03T17:00:00+04:30', '2009-02-06T17:00:00+03:30', '2010-06-04T17:00:00+04:30', '2011-01-07T17:00:00+03:30']:
        rows.append(f'{t},USD,High Impact Expected,Non-Farm Employment Change,100K,90K,80K,')
    rows.append('2013-09-06T00:00:00+04:30,USD,High Impact Expected,Non-Farm Employment Change,169K,178K,80K,')
    rows.append('2014-01-10T00:00:00+03:30,USD,High Impact Expected,Non-Farm Employment Change,74K,197K,80K,')
    rows.append('2014-01-10T00:00:00+03:30,USD,High Impact Expected,Rare Speech,,,,')          # no timed history → dropped
    p = tmp_path / 'cal.csv'; p.write_text('\n'.join(rows) + '\n')
    cal = ns.load_archive([p])
    fixed, info = ns.impute_times(cal)
    got = fixed[fixed['local_date'].isin(['2013-09-06', '2014-01-10'])]['time'].dt.strftime('%Y-%m-%d %H:%M').tolist()
    assert got == ['2013-09-06 12:30', '2014-01-10 13:30']          # 08:30 New York in summer and in winter
    assert info['dropped'] == 1 and 'Rare Speech' not in set(fixed['event'])
