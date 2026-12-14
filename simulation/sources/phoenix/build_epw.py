"""Build July/August 1–30 2024 Phoenix paired EPW candidates.
Usage: python build_epw.py --raw raw --out weather/07 --month 7
Requires pandas and numpy. No network, no random inputs.
"""
import argparse,csv,hashlib,json,math,re
from pathlib import Path
import numpy as np
import pandas as pd
Q={'0','1','4','5'}
PARAM={'T2M':'nasa_t','RH2M':'nasa_rh','WS10M':'nasa_wind','ALLSKY_SFC_SW_DWN':'ghi','ALLSKY_SFC_SW_DNI':'dni','ALLSKY_SFC_SW_DIFF':'dhi'}

def decode(d,col,i,q,missing,scale=1):
    f=d[col].str.split(',',expand=True); v=pd.to_numeric(f[i],errors='coerce');return (v*scale).where(f[q].isin(Q)&(v.abs()!=missing))
def nearest(s,t,maxmin):
    s=s.dropna().sort_index(); s=s[~s.index.duplicated(keep='first')]; ix=s.index.get_indexer(t,method='nearest',tolerance=pd.Timedelta(minutes=maxmin)); out=np.full(len(t),np.nan); offset=out.copy(); ok=ix>=0;out[ok]=s.iloc[ix[ok]].values; offset[ok]=(s.index[ix[ok]]-t[ok]).total_seconds()/60;return out,offset

def linear(s,t,maxgap=120):
    s=s.dropna().sort_index();s=s[~s.index.duplicated(keep='first')];x=s.index.as_unit("ns").asi8; y=t.as_unit("ns").asi8;i=np.searchsorted(x,y);i=np.clip(i,1,len(x)-1); gap=(x[i]-x[i-1])/60e9;ok=(y>=x[0])&(y<=x[-1])&(gap<=maxgap);v=np.interp(y,x,s.values);v[~ok]=np.nan;return v,gap

def sat(t): return 6.112*np.exp(17.62*t/(243.12+t))
def dew(t,rh):
    a=np.log(rh/100)+17.62*t/(243.12+t);return 243.12*a/(17.62-a)
def infrared(t,dp,n): return (0.787+0.764*np.log((dp+273.15)/273.))* (1+.0224*n-.0035*n*n+.00028*n*n*n)*5.6697e-8*(t+273.15)**4

def solar_cos(t,lat,lon):
    # NOAA approximate solar geometry, local standard clock; diagnostic only.
    d=t.dayofyear.to_numpy();h=t.hour.to_numpy()+t.minute.to_numpy()/60
    g=2*np.pi/365*(d-1+(h-12)/24)
    e=229.18*(.000075+.001868*np.cos(g)-.032077*np.sin(g)-.014615*np.cos(2*g)-.040849*np.sin(2*g))
    dec=.006918-.399912*np.cos(g)+.070257*np.sin(g)-.006758*np.cos(2*g)+.000907*np.sin(2*g)-.002697*np.cos(3*g)+.00148*np.sin(3*g)
    ha=np.deg2rad((h*60+e+4*lon+420)/4-180); phi=np.deg2rad(lat)
    return np.sin(phi)*np.sin(dec)+np.cos(phi)*np.cos(dec)*np.cos(ha)

def main(raw,out,month):
    from datetime import date
    mon=f"{month:02d}"; startdate=f"2024-{mon}-01"; weekday=date(2024,month,1).strftime("%A")
    out.mkdir(parents=True,exist_ok=True)
    paths=[raw/'72278023183.csv',raw/f'Phoenix_2024{mon}.json']; d=pd.read_csv(paths[0],dtype=str,low_memory=False); n=json.loads(paths[1].read_text());assert set(d.STATION)=={'72278023183'} and n['header']['time_standard']=='UTC'; assert n['header']['start']==f'2024{mon}01' and n['header']['end']==f'2024{mon}31'; assert abs(n['geometry']['coordinates'][0]+112.01)<1e-6 and abs(n['geometry']['coordinates'][1]-33.43)<1e-6; assert all(n['parameters'][k]['units']=='Wh/m^2' for k in ('ALLSKY_SFC_SW_DWN','ALLSKY_SFC_SW_DNI','ALLSKY_SFC_SW_DIFF'))
    lat,lon,elev=map(float,d[['LATITUDE','LONGITUDE','ELEVATION']].iloc[0]); assert all(d[c].nunique()==1 for c in ['LATITUDE','LONGITUDE','ELEVATION'])
    d['ts']=pd.to_datetime(d.DATE,utc=True);d['rank']=np.where(d.REPORT_TYPE.eq('FM-15'),0,1);d=d.sort_values(['ts','rank'],kind='stable').set_index('ts');
    d['t']=decode(d,'TMP',0,1,9999,.1);d['dp']=decode(d,'DEW',0,1,9999,.1);d['pressure']=decode(d,'MA1',2,3,99999,10);d['wind']=decode(d,'WND',3,4,9999,.1);d['dir']=decode(d,'WND',0,1,999);d['cloud_okta']=decode(d,'GF1',0,2,99).where(lambda s:s.between(0,8));d['vis']=decode(d,'VIS',0,1,999999,.001);d['ceil']=decode(d,'CIG',0,1,99999)
    # One-hour precipitation amounts only; zero traces retained as recorded, not inferred for missing rows.
    d['rain']=decode(d,'AA1',1,3,9999,.1).where(d.AA1.str.startswith('01,',na=False));
    p=pd.DataFrame({v:pd.Series(n['properties']['parameter'][k],dtype=float) for k,v in PARAM.items()});p.index=pd.to_datetime(p.index,format='%Y%m%d%H',utc=True);p=p.sort_index();assert len(p)==744 and p.index.equals(pd.date_range(startdate,periods=744,freq='h',tz='UTC'));assert p.notna().all().all() and (p!=-999).all().all()
    start=pd.date_range(startdate+' 07:00',periods=720,freq='h',tz='UTC');end=start+pd.Timedelta(hours=1);mid=start+pd.Timedelta(minutes=30);local=start.tz_convert('America/Phoenix');a=p.loc[start].copy();a.index.name='utc_interval_start';a['local_interval_start']=local.astype(str);a['utc_interval_end']=end.astype(str)
    # Air state at interval end; interpolate actual observations by timestamp and NASA means at nominal centres.
    for col in ['t','dp','pressure','wind']:
        vals,gap=linear(d[col],end,180 if col=='pressure' else 120);a['noaa_'+col]=vals;a['noaa_'+col+'_bracket_min']=gap
    # NASA temperature, vapour pressure and wind: approximate endpoint from adjacent hourly means.
    pp=p.copy();pp.index=pp.index+pd.Timedelta(minutes=30);pp['vp']=sat(pp.nasa_t)*pp.nasa_rh/100
    for col in ['nasa_t','nasa_wind','vp']:
        a[col+'_end'],_=linear(pp[col],end,60)
    a['nasa_dp_end']=dew(a.nasa_t_end,100*a.vp_end/sat(a.nasa_t_end));a['nasa_rh_end']=100*a.vp_end/sat(a.nasa_t_end)
    # Preserve non-interpolated radiation sums. Direction and clouds categorical/nearest observations.
    for col,t,limit in [('cloud_okta',end,120),('dir',end,240),('vis',end,120),('ceil',end,120),('rain',end,35)]:
        a['noaa_'+col],a['noaa_'+col+'_offset_min']=nearest(d[col],t,limit)
    # A calm wind has no direction; use 0 only when calm. For variable direction nearest valid directional report is a proxy.
    a['noaa_dir_raw'],a['noaa_dir_raw_offset_min']=nearest(d.dir,end,35)
    a['wind_direction_proxy']=a.noaa_dir_raw.isna() & a.noaa_wind.gt(0)
    a['direction_B']=a.noaa_dir
    a['noaa_dir']=a.noaa_dir.where(a.noaa_wind>0,0)
    a['cloud_fallback']=a.noaa_cloud_okta.isna()
    layers=pd.concat([decode(d,c,0,1,99).where(lambda s:s.between(0,8)) for c in ['GA1','GA2','GA3']],axis=1).max(axis=1)
    a['layer_max_okta'],a['layer_offset_min']=nearest(layers,end,60)
    a['cloud_layer_proxy']=a.cloud_fallback & a.layer_max_okta.notna()
    a['cloud_default']=a.cloud_fallback & a.layer_max_okta.isna()
    a['cloud_tenths']=(a.noaa_cloud_okta.fillna(a.layer_max_okta)*10/8).round().fillna(5)
    # explicit proxy for opaque sky: GF1 opaque field is unavailable. Fraction mapped from total reported cover.
    a['opaque_proxy_tenths']=a.cloud_tenths
    a['noaa_rh']=100*sat(a.noaa_dp)/sat(a.noaa_t)
    for col in ['noaa_t','noaa_dp','noaa_pressure','noaa_wind','noaa_dir','cloud_tenths','nasa_t_end','nasa_dp_end','nasa_rh_end','nasa_wind_end']:
        if a[col].isna().any(): raise ValueError(f'{col} missing {a[col].isna().sum()}')
    for col in ['noaa_rh','nasa_rh_end']: assert a[col].between(0,100.01).all(),col
    assert (a.noaa_dp<=a.noaa_t).all() and (a.nasa_dp_end<=a.nasa_t_end).all()
    assert a.noaa_pressure.between(90000,105000).all() and a.noaa_dir.between(0,360).all()
    assert (a[['ghi','dni','dhi','noaa_wind','nasa_wind_end']]>=0).all().all()
    # Solar geometry diagnostic: approximate max elevation across interval; raw radiation diagnostic before the documented DHI clipping.
    cos=np.stack([solar_cos((start+pd.Timedelta(minutes=m)).tz_convert('America/Phoenix'),lat,lon) for m in range(0,61,5)])
    a['sun_max_cos']=cos.max(axis=0);a['sun_mean_positive_cos']=np.maximum(cos,0).mean(axis=0);a['solar_closure_residual_wh_m2']=a.ghi-a.dhi-a.dni*a.sun_mean_positive_cos
    # Preserve raw radiation; enforce DHI <= GHI with logged minimal clipping for both A/B.
    a['dhi_raw']=a.dhi.copy();a['dhi_correction']=np.maximum(a.dhi-a.ghi,0);a['dhi']=np.minimum(a.dhi,a.ghi)
    a['solar_closure_residual_corrected_wh_m2']=a.ghi-a.dhi-a.dni*a.sun_mean_positive_cos
    a['ir_A']=infrared(a.noaa_t,a.noaa_dp,a.opaque_proxy_tenths);a['ir_B']=infrared(a.nasa_t_end,a.nasa_dp_end,a.opaque_proxy_tenths)
    for v in ['ir_A','ir_B']:assert a[v].between(150,650).all()
    def write_epw(kind):
        f=out/f'Phoenix_2024_{mon}01-30_{kind}.epw';isA=kind.startswith('A');hdr=[['LOCATION','Phoenix Sky Harbor','AZ','USA','NOAA-NASA historical hybrid','722780',lat,lon,-7,elev],['DESIGN CONDITIONS',0],['TYPICAL/EXTREME PERIODS',0],['GROUND TEMPERATURES',0],['HOLIDAYS/DAYLIGHT SAVINGS','Yes',0,0,0],['COMMENTS 1','Paper 6 historical candidate; 2024 selected month 1-30 MST; not TMY; not fully observed'],['COMMENTS 2','See provenance CSV and README; opaque sky proxy; longwave calculated; missing auxiliary fields use EPW sentinels'],['DATA PERIODS',1,1,'Historical',weekday,f'{month}/1/2024',f'{month}/30/2024']]
        with f.open('w',newline='') as fp:
            w=csv.writer(fp,lineterminator='\n');w.writerows(hdr)
            for j,(_,r) in enumerate(a.iterrows()):
                z=local[j];T,dp,rh,wind,ir=(r.noaa_t,r.noaa_dp,r.noaa_rh,r.noaa_wind,r.ir_A) if isA else (r.nasa_t_end,r.nasa_dp_end,r.nasa_rh_end,r.nasa_wind_end,r.ir_B)
                # 22 pairs in documented EPW source flag order; 0 denotes non-definable uncertainty.
                flags=('B8B8E8B8' if isA else 'E8E8E8B8')+'?0'*8+('E8B8' if isA else 'E8E8')+'E8E8'+'E8E8'+'?0'*4
                assert len(flags)==44
                row=[z.year,z.month,z.day,z.hour+1,60,flags,round(T,3),round(dp,3),round(rh,2),round(r.noaa_pressure),9999,9999,round(ir,2),round(r.ghi,2),round(r.dni,2),round(r.dhi,2),999999,999999,999999,9999,round(r.noaa_dir if isA else r.direction_B),round(wind,3),round(r.cloud_tenths,2),round(r.opaque_proxy_tenths,2),round(r.noaa_vis,3) if pd.notna(r.noaa_vis) else 9999,round(r.noaa_ceil) if pd.notna(r.noaa_ceil) else 99999,9,'999999999',999,.999,999,99,999,round(r.noaa_rain,2) if pd.notna(r.noaa_rain) else 999,1 if pd.notna(r.noaa_rain) else 99]
                assert len(row)==35;w.writerow(row)
        lines=list(csv.reader(f.open()));assert len(lines)==728 and all(len(row)==35 for row in lines[8:]);assert [(int(r[1]),int(r[2]),int(r[3]),int(r[4])) for r in lines[8:]]==[(z.month,z.day,z.hour+1,60) for z in local];return f
    fa=write_epw('A_NOAA_informed');fb=write_epw('B_NASA_based_hybrid');a.to_csv(out/'weather_provenance_hourly.csv',float_format='%.6f')
    diff=a.nasa_t_end-a.noaa_t;stats={'n':len(a),'local_first':str(local[0]),'local_last_interval_start':str(local[-1]),'raw_nasa_hours':len(p),'A_mean_c':float(a.noaa_t.mean()),'B_mean_c':float(a.nasa_t_end.mean()),'A_min_c':float(a.noaa_t.min()),'A_max_c':float(a.noaa_t.max()),'B_min_c':float(a.nasa_t_end.min()),'B_max_c':float(a.nasa_t_end.max()),'bias_B_minus_A_c':float(diff.mean()),'mae_c':float(diff.abs().mean()),'rmse_c':float(np.sqrt((diff**2).mean())),'above_46_111_A':int((a.noaa_t>46.111).sum()),'above_46_111_B':int((a.nasa_t_end>46.111).sum()),'ghi_kwh_m2':float(a.ghi.sum()/1000),'dni_kwh_m2':float(a.dni.sum()/1000),'dhi_kwh_m2':float(a.dhi.sum()/1000),'night_nonzero_solar_hours':int(((a.sun_max_cos<-.02)&(a[['ghi','dni','dhi']].max(axis=1)>1)).sum()),'closure_mae_wh_m2':float(a.solar_closure_residual_wh_m2.abs().mean()),'closure_max_abs_wh_m2':float(a.solar_closure_residual_wh_m2.abs().max()),'wind_direction_proxy_hours':int(a.wind_direction_proxy.sum()),'cloud_fallback_hours':int(a.cloud_fallback.sum()),'cloud_layer_proxy_hours':int(a.cloud_layer_proxy.sum()),'cloud_default_hours':int(a.cloud_default.sum()),'dhi_exceeds_ghi_hours':int((a.dhi_correction>0).sum()),'dhi_correction_max_Wh_m2':float(a.dhi_correction.max()),'dhi_correction_total_Wh_m2':float(a.dhi_correction.sum()),'solar_closure_abs_gt_50_hours':int((a.solar_closure_residual_wh_m2.abs()>50).sum()),'pressure_bracket_gt_120_min':int((a.noaa_pressure_bracket_min>120).sum()),'cloud_offset_gt_60_min':int((a.noaa_cloud_okta_offset_min.abs()>60).sum()),'rain_missing_hours':int(a.noaa_rain.isna().sum()),'rain_nonzero_reported_hours':int((a.noaa_rain>0).sum()),'pressure_min_pa':float(a.noaa_pressure.min()),'pressure_max_pa':float(a.noaa_pressure.max()),'ir_A_range':[float(a.ir_A.min()),float(a.ir_A.max())],'ir_B_range':[float(a.ir_B.min()),float(a.ir_B.max())],'files':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in paths+[fa,fb]},'status':'Static candidate checks only; EnergyPlus not executed.'}
    (out/'QA_summary.json').write_text(json.dumps(stats,indent=2)+'\n');print(json.dumps(stats,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--month',type=int,choices=[7,8],required=True);a=p.parse_args();main(a.raw,a.out,a.month)
