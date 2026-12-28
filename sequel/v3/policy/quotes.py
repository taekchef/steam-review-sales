"""Expand the V2 reference price panel to newly covered titles. Raw sources are optional."""
from extract import OUT,BASE,RAW,archive,put,pd,np
import sys
from pathlib import Path
sys.path.insert(0,str(BASE.parent/'v2/pricing'))
import build

def main():
    folder=Path(sys.argv[1]) if len(sys.argv)>1 else RAW/'pricing'
    if len(sys.argv)==1:build.sources(folder)
    games=archive('games_all')
    extras=pd.read_csv(OUT/'calendar.csv.gz')
    ids=set(games.id)|set(extras.id)
    for market,(loader,suffix,end,ccy) in {
            'us':(build.america,'Steam-Sales-Prediction/data/processed/history_cleaned.parquet','2026-05-01','usd'),
            'ca':(build.canada,'Steam-SaleWaitingGame/site/data','2026-10-01','cad')}.items():
        build.END=pd.Timestamp(end)
        p=build.monthly(loader(folder/suffix,ids),ccy)
        known=pd.read_csv(BASE.parent/'v2/pricing'/f'{market}.csv.gz').set_index(['id','t'])
        x=p.set_index(['id','t'])
        i=x.index.intersection(known.index)
        np.testing.assert_allclose(x.loc[i,ccy],known.loc[i,ccy],rtol=1e-6)
        p=x[~x.index.isin(known.index)].reset_index()
        print(market,'extension',len(p),p.id.nunique(),flush=True)
        put(p,market+'_new')
if __name__=='__main__':main()
