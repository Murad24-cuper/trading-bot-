"""Shows how the calendar archive's clock relates to New York 08:30 releases (read-only diagnostic)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from src.research import news_study as ns

path = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/news_archive/ff_2007_2025.csv')
raw = pd.read_csv(path, dtype=str, keep_default_na=False)
print('columns:', list(raw.columns)); print(raw.head(3).to_string()[:1500])
nfp = raw[raw['Event'].str.contains('Non-Farm Employment Change') & ~raw['Event'].str.contains('ADP') & (raw['Currency'] == 'USD')]
print('\nNFP raw rows (every 20th):'); print(nfp.iloc[::20][['DateTime', 'Event', 'Actual', 'Forecast']].to_string())
cal = ns.load_archive([path])
name = cal['event'].str.lower()
usd = cal[(cal['currency'] == 'USD') & name.str.contains('|'.join(ns.NY_0830)) & ~name.str.contains('adp|bond|auction|speaks')]
exp = (usd['time'].dt.tz_convert('America/New_York').dt.normalize() + pd.to_timedelta(510, unit='min')).dt.tz_convert('UTC')
diff = ((exp - usd['time']).dt.total_seconds() / 60).round()
print('\nexpected 08:30 NY − archive time, minutes (top 15):'); print(diff.value_counts().head(15).to_string())
usd = usd.assign(diff=diff, ny=usd['time'].dt.tz_convert('America/New_York').dt.strftime('%H:%M'), year=usd['time'].dt.year)
print('\nmost common New York clock time per event:'); print(usd.groupby('event')['ny'].agg(lambda s: s.value_counts().index[0] + f' ({s.value_counts().iloc[0]}/{len(s)})').head(40).to_string())
print('\nNFP New York time by year:'); n2 = usd[usd['event'].str.contains('Non-Farm') ]
print(n2.groupby('year')['ny'].agg(lambda s: ', '.join(f'{k}×{v}' for k, v in s.value_counts().head(3).items())).to_string())
