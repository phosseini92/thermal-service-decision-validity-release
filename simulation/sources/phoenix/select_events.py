"""Weather-only deterministic selector. No building outputs are accepted.
Inputs: raw/{station}.csv, raw/{city}_{202406,202407,202408}.json.
Outputs candidate table and frozen event dates. Does not construct EPWs.
"""
import argparse,hashlib,json
from pathlib import Path
from datetime import timezone,timedelta
import numpy as np,pandas as pd
CITIES={'Phoenix':('72278023183',-7,33.43,-112.01),'Houston':('72243012960',-6,29.98438,-95.36072)}
MONTHS=['202406','202407','202408']; Q={'0','1','4','5'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def weather(raw,city):
    station,offset,lat,lon=CITIES[city]; p=raw/(station+'.csv'); d=pd.read_csv(p,dtype=str,low_memory=False); assert set(d.STATION)=={station}; d['ts']=pd.to_datetime(d.DATE,utc=True);d['priority']=np.where(d.REPORT_TYPE.eq('FM-15'),0,1)
    q=d.TMP.str.split(',',expand=True); v=pd.to_numeric(q[0],errors='coerce'); d['T']=(v/10).where(q[1].isin(Q)&v.abs().ne(9999));d=d.dropna(subset=['T']).sort_values(['ts','priority'],kind='stable').drop_duplicates('ts')
    # Explicit UTC hour starts and NOAA endpoint states. pandas unit independent.
    x=d.ts.astype('datetime64[ns, UTC]').astype('int64').to_numpy()/1e9
    nasa=[]; sources=[p]
    for m in MONTHS:
        f=raw/(city+'_'+m+'.json');sources.append(f); n=json.loads(f.read_text());assert n['header']['time_standard']=='UTC'; assert n['header']['start']==m+'01'; end=pd.Period(m,freq='M').end_time.strftime('%Y%m%d'); assert n['header']['end']==end
        assert abs(n['geometry']['coordinates'][0]-lon)<.02 and abs(n['geometry']['coordinates'][1]-lat)<.02
        key='ALLSKY_SFC_SW_DWN';assert n['parameters'][key]['units']=='Wh/m^2'; s=pd.Series(n['properties']['parameter'][key],dtype=float);s.index=pd.to_datetime(s.index,format='%Y%m%d%H',utc=True); assert s.sort_index().index.equals(pd.date_range(m+'01',periods=pd.Period(m,freq='M').days_in_month*24,freq='h',tz='UTC'));nasa.append(s)
    ghi=pd.concat(nasa).sort_index();tz=timezone(timedelta(hours=offset)); parts=[]
    for m in MONTHS:
        t=pd.date_range(pd.Timestamp(pd.to_datetime(m+'01',format='%Y%m%d'),tz=tz),periods=720,freq='h'); y=(t.tz_convert('UTC')+pd.Timedelta(hours=1)).astype('datetime64[ns, UTC]').astype('int64').to_numpy()/1e9
        i=np.clip(np.searchsorted(x,y),1,len(x)-1); ok=(y>=x[0])&(y<=x[-1])&((x[i]-x[i-1])<=7200); exact=np.isin(y,x);T=np.where(ok|exact,np.interp(y,x,d['T'].to_numpy()),np.nan)
        G=ghi.reindex(t.tz_convert('UTC')).to_numpy();G=np.where(np.isfinite(G)&(G>=0),G,np.nan);parts.append(pd.DataFrame({'T_C':T,'GHI_Wh_m2':G},index=t.tz_localize(None)))
    return pd.concat(parts),{p.name:sha(p) for p in sources}
def select(a,b):
    rows=[]
    for m in [6,7,8]:
        month=pd.Timestamp(2024,m,1); h=pd.date_range(month,periods=720,freq='h'); aa=a.reindex(h);bb=b.reindex(h); ok=bool(np.isfinite(aa.to_numpy()).all() and np.isfinite(bb.to_numpy()).all())
        for day in range(8,28):
            t=pd.Timestamp(2024,m,day,8)
            if t.weekday()>3:continue
            row={'start':t,'eligible':ok,'reason':'OK' if ok else 'missing/invalid 30-day T or GHI in either city'}
            if ok:
                for city,w in [('Phoenix',aa),('Houston',bb)]:
                    g=w.loc[t:t+pd.Timedelta(hours=29)];assert len(g)==30
                    row[city+'_mean_T_C']=g.T_C.mean();row[city+'_max_T_C']=g.T_C.max();row[city+'_GHI_kWh_m2']=g.GHI_Wh_m2.sum()/1000
            rows.append(row)
    df=pd.DataFrame(rows);q=df[df.eligible].copy(); assert len(q)>=3,'Insufficient weather-only eligible dates; stop, no outcome-based substitution'
    q['heat_rank']=q.Phoenix_mean_T_C.rank(method='average',pct=True);q['low_solar_rank']=(-q.Phoenix_GHI_kWh_m2).rank(method='average',pct=True);q['compound_score']=(q.heat_rank+q.low_solar_rank)/2;median=q.Phoenix_mean_T_C.median();selected=[]
    for regime,rank,hot in [('H1_heat','heat_rank',False),('H2_hot_low_solar','low_solar_rank',True),('H3_compound','compound_score',True)]:
        r=q.copy();
        if hot:r=r[r.Phoenix_mean_T_C>=median]
        for old in selected:r=r[(r.start-old['start']).abs()>=pd.Timedelta(days=7)]
        if r.empty:raise ValueError('No eligible separated candidate for '+regime+'; stop rather than relax criteria')
        winner=r.sort_values([rank,'start'],ascending=[False,True]).iloc[0].to_dict();winner.update(regime=regime,end=winner['start']+pd.Timedelta(hours=30),recovery_end=winner['start']+pd.Timedelta(hours=78));selected.append(winner)
    df=df.merge(q[['start','heat_rank','low_solar_rank','compound_score']],on='start',how='left');return df,pd.DataFrame(selected)
def main():
    p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True); x,h=weather(a.raw,'Phoenix');y,j=weather(a.raw,'Houston');c,s=select(x,y);c.to_csv(a.out/'weather_candidates.csv',index=False);s.to_csv(a.out/'selected_events.csv',index=False);(a.out/'weather_hashes.json').write_text(json.dumps(h|j,indent=2)+'\n');print(s.to_string(index=False))
if __name__=='__main__':main()
