"""Offline American game purchases. --rebuild reads exactly six product/price/date fields."""
import argparse
import hashlib
import os
from pathlib import Path
from zipfile import ZipFile

for env in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[env] = '1'
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PARQUET = HERE.parent / '.cache/raw/purchases.parquet'
SHA256 = '5b7674870f14e3e9c0b230e47ab570835a8b516f20aea9b8aa3aa34a1f4711c7'
COLUMNS = ['Category','ASIN/ISBN (Product Code)','Title','Order Date',
           'Quantity','Purchase Price Per Unit']
ALLOWED = {'PHYSICAL_VIDEO_GAME_SOFTWARE','DOWNLOADABLE_VIDEO_GAME','CONSOLE_VIDEO_GAMES',
           'ABIS_DOWNLOADABLE_SOFTWARE','ABIS_VIDEO_GAMES','Video Game','SOFTWARE_GAMES',
           'VIDEO_GAME','PHYSICAL_SOFTWARE','SOFTWARE'}
GENRES = ['strategy','narrative','simulation','puzzle_table','turn_based','sport','racing','rhythm']
GROUPS = {'three':GENRES[:3], 'core':GENRES[:5], 'sport_racing':GENRES[5:7], 'all':GENRES}
WEEK = ['sku','wk']
ORIGIN = pd.Timestamp('2018-01-01')


def save(frame, name):
    comp = {'method':'gzip','mtime':0} if name.endswith('.gz') else None
    frame.to_csv(HERE/name, index=False, compression=comp, lineterminator='\n')


def legacy():
    with ZipFile(next((HERE.parents[1]/'restored').glob('*外部*.zip'))) as z:
        def get(key):
            return pd.read_csv(z.open(next(f for f in z.namelist()
                                           if f.endswith('data/us_'+key+'.csv.gz'))),
                               compression='gzip')
        return get('catalog'),get('weeks')


def rebuild(catalog):
    import pyarrow.parquet as pq
    assert hashlib.sha256(PARQUET.read_bytes()).hexdigest() == SHA256
    old, expected = legacy()
    assert len(old) == old.sku.nunique() == 2052
    assert catalog.sku.isin(old.sku).equals(catalog.source.eq('v2'))
    assert len(catalog.merge(old, left_on=['sku','v2_brand','v2_work_key'],
                             right_on=['sku','brand','work_key'])) == catalog.source.eq('v2').sum()
    p = pq.ParquetFile(PARQUET)
    assert p.metadata.num_rows == 1850717
    skus = set(catalog.sku) | set(old.sku)
    selections = []
    for batch in p.iter_batches(columns=COLUMNS, use_threads=False):
        frame = batch.to_pandas()
        frame.columns = ['category','sku','title','date','units','price']
        selections.append(frame.loc[frame.sku.isin(skus)])
    raw = pd.concat(selections,ignore_index=True)
    raw['wk'] = (pd.to_datetime(raw.date)-ORIGIN).dt.days // 7
    units = pd.to_numeric(raw.units)
    assert units.gt(0).all() and units.mod(1).eq(0).all()
    raw['units'] = units.astype(int)
    raw['cents'] = (pd.to_numeric(raw.price)*raw.units*100).round().astype(int)
    assert raw.cents.gt(0).all()
    # Identical version-2 week reconciliation, no respondent field.
    sums = raw.groupby(WEEK,as_index=False)[['units','cents']].sum()
    matched = sums.merge(expected, on=WEEK+['units','cents'], validate='1:1')
    assert len(matched)==5133 and matched.units.sum()==6219
    checked = raw.merge(matched[WEEK],on=WEEK,validate='m:1')
    added = raw[raw.sku.isin(catalog.loc[catalog.source.eq('added'),'sku'])]
    eligible = pd.concat([checked,added],ignore_index=True)
    eligible = eligible.merge(catalog[['sku','source','example_title']],on='sku',validate='m:1')
    keep = eligible.category.isin(ALLOWED) & eligible.title.notna()
    selected = eligible[keep].copy()
    # Approved same-SKU changes in the title string (regional or edition wording).
    variants = {
        'B01N1081RO': 'Mario Kart 8 Deluxe (Nintendo Switch) (EU Version)',
        'B095D634SZ': 'My Frend Peppa Pig Complete Edition- Nintendo Switch',
        'B07BP3J6RG': 'Dragon Quest XI: Echoes of An Elusive Age - PlayStation 4',
        'B07PYT8GK9': 'AI: The Somnium Files Standard Edition - Nintendo Switch',
    }
    assert (selected.title.eq(selected.example_title) |
            selected.title.eq(selected.sku.map(variants))).all()
    # Every SKU must have at least one title matching the manual whitelist.
    assert set(selected.loc[selected.example_title==selected.title,'sku']) == set(catalog.sku)
    print('Non-software or missing metadata, units dropped',
          eligible[~keep].groupby('source').units.sum().to_dict())

    # Calendar sensitivity is reproducible without keeping dates. Check that the single
    # added item in week 260 falls on 2023-01-01 and that V2 has no such boundary item.
    boundary = selected[(selected.wk==260)&selected.source.eq('added')]
    assert len(boundary)==1 and boundary.date.iloc[0]=='2023-01-01'
    assert pd.to_datetime(checked.date).max() < pd.Timestamp('2023-01-01')
    sku_weeks = selected.groupby(WEEK,as_index=False)[['units','cents']].sum()
    save(sku_weeks,'sku_weeks.csv.gz')
    # No row-level or account data leave this function.
    audit = []
    for label,frame in [('archive',expected),('v2',matched)]:
        audit.append([label,frame.sku.nunique(),len(frame),frame.units.sum(),frame.cents.sum()])
    save(pd.DataFrame(audit,columns=['base','skus','sku_weeks','units','cents']),'baseline.csv')


def describe(x):
    n_weeks = x.groupby('sku').size()
    prices = np.repeat((x.cents / x.units / 100).to_numpy(), x.units.to_numpy())
    q = np.quantile(prices,[0,.1,.25,.50,.75,.90,1])
    return {'skus':len(n_weeks), 'sku_weeks':len(x), 'multiweek_skus':n_weeks.gt(1).sum(),
            'units':x.units.sum(), 'usd':round(x.cents.sum()/100,2),
            'under20_units':x.loc[x.cents.lt(2000*x.units),'units'].sum(),
            'single_unit_weeks':x.units.eq(1).sum(),
            'mean_usd':round(prices.mean(),2),
            **dict(zip(['min','p10','p25','p50','p75','p90','max'],q.round(2)))}



def decompose(x):
    # Exact midpoint decomposition of the added-vs-legacy price gap across the 8 genres.
    totals = x.groupby(['genre','source'])[['units','cents']].sum()
    p = (totals.cents / totals.units / 100).unstack()
    q = totals.units.unstack()
    s = q/q.sum()
    z = pd.DataFrame({'v2_share':s.v2, 'added_share':s.added,
                      'v2_usd':p.v2, 'added_usd':p.added,
                      'within':(p.added-p.v2)*(s.v2+s.added)/2,
                      'mix':(s.added-s.v2)*(p.added+p.v2)/2})
    assert np.isclose((s.added*p.added).sum()-(s.v2*p.v2).sum(),z['within'].sum()+z.mix.sum())
    save(z.round(8).reset_index(),'price_mix.csv')


def report(catalog):
    weeks = pd.read_csv(HERE/'sku_weeks.csv.gz')
    assert list(weeks.columns)==WEEK+['units','cents']
    assert (weeks[['units','cents']]>0).all().all() and not weeks.duplicated(WEEK).any()
    assert set(weeks.sku)==set(catalog.sku) and weeks.wk.between(0,272).all()
    df = weeks.merge(catalog[['sku','source','genre']],on='sku',validate='m:1')

    new = df[df.source.eq('added')]
    df = df[df.wk<=260]
    assert df.groupby('source').units.sum().to_dict()=={'added':476, 'v2':1806}
    assert len(new.query('wk==260'))==1
    alt = []
    for label, subset in [
        ('weeks_0_260',new[new.wk<=260]), ('calendar_2018_2022',new[new.wk<260]),
        ('weeks_261_plus',new[new.wk>260]), ('full_file',new),
    ]:
        for scope, genres in GROUPS.items():
            part = subset[subset.genre.isin(genres)]
            alt.append({'period':label,'scope':scope,**describe(part)})
    save(pd.DataFrame(alt),'sensitivity.csv')
    decompose(df)
    # Sensitivity to product version, isolated purchases and outlying unit values.
    markers = r'(?i)bundle|collection|trilogy|remaster|renewed|expansion|double pack|twin pack|megapack'
    flagged = catalog.loc[catalog.example_title.str.contains(markers),'sku']
    checks = []
    for check, part in [
        ('all', df),
        ('no_marked_versions',df[~df.sku.isin(flagged)]),
        ('single_unit_weeks',df[df.units.eq(1)]),
        ('at_most_100',df[df.cents.le(10000*df.units)]),
        ('multiweek_skus',df[df.sku.duplicated(keep=False)]),
    ]:
        for source, sample in part.groupby('source'):
            checks.append({'check':check,'source':source,**describe(sample)})
    save(pd.DataFrame(checks),'price_checks.csv')
    rows = []
    for scope,genres in {**{k:[k] for k in GENRES},**GROUPS}.items():
        sub = df[df.genre.isin(genres)]
        for label,part in list(sub.groupby('source')) + [('combined',sub)]:
            rows.append({'scope':scope,'source':label,**describe(part)})
    result = pd.DataFrame(rows)
    save(result,'summary.csv')
    added = result.query("source=='added' and scope=='all'").iloc[0]
    assert added.units == df.query("source=='added'").units.sum()
    base = pd.read_csv(HERE/'baseline.csv')
    assert base.units.tolist()==[6227,6219]
    for col in ['units','sku_weeks','skus']:
        base['expanded_'+col] = base[col] + added[col]
    base['expanded_cents'] = base.cents + round(added.usd*100)
    save(base,'expansion.csv')
    print(base.to_string(index=False))
    print(result[result.scope.isin(GROUPS) | result.source.eq('added')].to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild',action='store_true',help='requires local source parquet and prior archive')
    args = parser.parse_args()
    catalog = pd.read_csv(HERE/'catalog.csv')
    assert catalog.sku.str.fullmatch('[A-Z0-9]{10}').all() and catalog.sku.is_unique
    assert catalog.example_category.isin(ALLOWED).all()
    assert set(catalog.source)=={'v2','added'}
    assert catalog.source.eq('v2').equals(catalog.v2_brand.notna())
    assert catalog.source.eq('v2').equals(catalog.v2_work_key.notna())
    assert set(catalog.genre)==set(GENRES)
    if args.rebuild:
        rebuild(catalog)
    report(catalog)


if __name__=='__main__':
    main()
