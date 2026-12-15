"""12ABCD | Residential Solar + Household hourly matching and scenario analysis.

Scope: Peninsular Malaysia, grid-connected, without battery. Solar uses
an observed historical-weather year as an *analogue* for future planning;
NOT a 12-month weather forecast. Household hourly values are an estimated
Ausgrid pattern applied to frozen-model monthly predictions, NOT direct ML
hourly forecasts. Export compensation is always RM0 in the default case.

Inputs: exported CSVs from 10ABC and 11ABC. The dashboard can call the pure
functions here without re-running either notebook or re-fitting models.

TNB Domestic General (RP4, 1 Jul 2025 - 31 Dec 2027) source:
https://myenergystats.st.gov.my/documents/d/guest/tariff-tnb-pdf-1
Regulated energy: 27.03 sen/kWh (monthly <=1500); 37.03 sen/kWh for all
units if monthly consumption exceeds 1500; capacity 4.55 sen/kWh; network
12.85 sen/kWh; retail RM10/month if above protected threshold.
2026 Sep-Dec 800kWh protection threshold:
https://mof.gov.my/portal/en/news/press-citations/electricity-bill-protection-for-domestic-users-expanded-to-800-kwh-pm-anwar

EEI (energy efficiency incentive) is included as a rate against the full
monthly consumption; source rate schedule should be checked for updates.
AFA, SST, and RE Fund (KWTBB) are intentionally NOT included in the default
indicative tariff estimate; no electricity-bill accuracy claim is made.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import calendar
from typing import Sequence

import numpy as np
import pandas as pd

TIMEZONE = 'Asia/Kuala_Lumpur'
TARIFF_REF = 'https://myenergystats.st.gov.my/documents/d/guest/tariff-tnb-pdf-1'
EEI_SEN_BY_MAX_KWH = [
    (200,25.0),(250,24.5),(300,22.5),(350,21.0),(400,17.0),
    (450,14.5),(500,12.0),(550,10.5),(600,9.0),(650,7.5),
    (700,5.5),(750,4.5),(800,4.0),(850,2.5),(900,1.0),
    (1000,0.5)
]


def _validate_hourly(df: pd.DataFrame, name: str, value_col: str, *, complete: bool = True) -> pd.DataFrame:
    if not {'time_local',value_col}.issubset(df.columns):
        raise ValueError(f'{name} requires time_local and {value_col}')
    d = df.copy()
    d['time_local'] = pd.to_datetime(d['time_local'], errors='raise')
    if d['time_local'].dt.tz is not None:
        # Explicitly preserve Malaysian clock time, NOT strip a UTC clock.
        d['time_local'] = d['time_local'].dt.tz_convert(TIMEZONE).dt.tz_localize(None)
    d[value_col] = pd.to_numeric(d[value_col], errors='raise')
    if d.empty or d.time_local.isna().any() or d.time_local.duplicated().any():
        raise ValueError(f'{name}: empty, missing or duplicated hourly times')
    if not np.isfinite(d[value_col].to_numpy(dtype=float)).all() or d[value_col].lt(0).any():
        raise ValueError(f'{name}: non-finite or negative kWh')
    d = d.sort_values('time_local').reset_index(drop=True)
    if complete and not d.time_local.diff().dropna().eq(pd.Timedelta(hours=1)).all():
        raise ValueError(f'{name}: hourly timeline has gaps')
    return d


def find_project_root(start: str | Path | None = None, override: str | Path | None = None) -> Path:
    if override:
        choices = [Path(override).expanduser()]
    else:
        cwd = Path(start or Path.cwd()).resolve()
        choices = [cwd,*cwd.parents,cwd/'FYP',cwd.parent/'FYP']
    for p in choices:
        if (p/'outputs/household_integration_v1/household_12m_hourly.csv').is_file() and (p/'outputs/solar_weather_pipeline_v1').is_dir():
            return p.resolve()
    raise FileNotFoundError('Cannot find completed 10ABC and 11ABC outputs. Set FYP_ROOT_OVERRIDE.')


def load_saved_inputs(root: str | Path, *, site_id: str='kuala_lumpur', history_months: int=12, historical_year: int=2023):
    """Read existing outputs, no training/no API calls, verify basic provenance."""
    root = Path(root)
    solar_folder = root/'outputs/solar_weather_pipeline_v1/historical'/site_id
    solar_csv = solar_folder/f'historical_{site_id}_hourly.csv'
    solar_manifest = solar_folder/f'historical_{site_id}_run_manifest.json'
    base = root/'outputs/household_integration_v1'
    monthly_csv = base/f'household_{history_months}m_monthly.csv'
    hourly_csv = base/f'household_{history_months}m_hourly.csv'
    for p in (solar_csv,solar_manifest,monthly_csv,hourly_csv):
        if not p.is_file(): raise FileNotFoundError(f'Run 10ABC/11ABC first. Missing {p}')
    provenance = json.loads(solar_manifest.read_text(encoding='utf8'))
    if provenance.get('mode') != 'historical' or provenance.get('site_id') != site_id:
        raise ValueError('Wrong solar source manifest / site')
    if abs(float(provenance.get('gtI_azimuth_training_degrees',float('nan')))-180)>1e-8:
        raise ValueError('Solar historical GTI source does not match trained azimuth=180 API parameter')
    if provenance.get('frozen_model_changed') is not False:
        raise ValueError('Unverified frozen solar source')
    solar = _validate_hourly(pd.read_csv(solar_csv),'Solar historical', 'solar_generation_kWh')
    if 'site_id' not in solar or solar.site_id.nunique()!=1 or solar.site_id.iloc[0]!=site_id:
        raise ValueError('Solar site ID mismatch')
    if 'pv_capacity_kwp' not in solar or solar.pv_capacity_kwp.nunique()!=1 or solar.pv_capacity_kwp.iloc[0] <= 0:
        raise ValueError('Original Solar PV capacity invalid')
    if solar.time_local.dt.year.nunique()!=1 or int(solar.time_local.dt.year.iloc[0])!=historical_year:
        raise ValueError('Solar history year mismatch')
    expected = (366 if calendar.isleap(historical_year) else 365)*24
    if len(solar)!=expected or solar.time_local.iloc[0]!=pd.Timestamp(historical_year,1,1) or solar.time_local.iloc[-1]!=pd.Timestamp(historical_year,12,31,23):
        raise ValueError(f'Planning analogue requires a COMPLETE historical year ({expected} hours)')
    monthly = pd.read_csv(monthly_csv)
    monthly['month'] = pd.to_datetime(monthly['month'])
    if 'predicted_kwh' not in monthly or len(monthly)!=12 or monthly.month.duplicated().any():
        raise ValueError('Expected a complete 12-month household forecast')
    monthly = monthly.sort_values('month').reset_index(drop=True)
    expected_months = pd.date_range(monthly.month.iloc[0],periods=12,freq='MS')
    if not monthly.month.equals(pd.Series(expected_months,name='month')):
        raise ValueError('Household monthly forecast months are not consecutive')
    household = _validate_hourly(pd.read_csv(hourly_csv),'Household', 'estimated_demand_kWh')
    if household.time_local.iloc[0]!=monthly.month.iloc[0] or household.time_local.iloc[-1]!=monthly.month.iloc[-1]+pd.offsets.MonthEnd(0)+pd.Timedelta(hours=23):
        raise ValueError('Household hourly and monthly periods are inconsistent')
    check = household.assign(month=household.time_local.dt.to_period('M').dt.to_timestamp()).groupby('month').estimated_demand_kWh.sum()
    aligned = monthly.set_index('month').predicted_kwh
    if not np.allclose(check.to_numpy(),aligned.reindex(check.index).to_numpy(),atol=1e-7,rtol=1e-10):
        raise ValueError('Household monthly/hourly totals differ')
    if len(household)!=sum(m.days_in_month*24 for m in monthly.month):
        raise ValueError('Household hourly rows incomplete')
    return solar,monthly,household,provenance


def map_historical_analogue(solar_history: pd.DataFrame, destination_hours: Sequence, *, source_year: int=2023) -> pd.DataFrame:
    """Map month/day/hour from a full historical year to future dates.

    Leap-day target deliberately errors instead of silently fabricating Feb29.
    Weekday and weather sequences are NOT claimed to be future forecasts.
    """
    s = _validate_hourly(solar_history,'Historical Solar','solar_generation_kWh')
    if s.time_local.dt.year.nunique()!=1 or s.time_local.dt.year.iloc[0]!=source_year:
        raise ValueError('Source year mismatch')
    if len(s)!=(366 if calendar.isleap(source_year) else 365)*24:
        raise ValueError('Requires complete source calendar year')
    target = pd.DatetimeIndex(pd.to_datetime(destination_hours))
    if target.tz is not None: target=target.tz_convert(TIMEZONE).tz_localize(None)
    if target.empty or target.has_duplicates or not target.is_monotonic_increasing:
        raise ValueError('Destination hourly timestamps must be unique and sorted')
    source_keys = s.time_local.dt.strftime('%m-%d %H')
    if source_keys.duplicated().any():raise ValueError('Source calendar key duplicated')
    mapping = pd.Series(s.solar_generation_kWh.to_numpy(float),index=source_keys)
    if 'pv_capacity_kwp' not in s or s.pv_capacity_kwp.nunique()!=1:
        raise ValueError('Source PV kWp not unique')
    keys = target.strftime('%m-%d %H')
    mapped = mapping.reindex(keys)
    if mapped.isna().any():
        missing=sorted(set(keys[mapped.isna()]))[:4]
        raise ValueError('Historical analogue cannot map target hours (Feb29 needs dedicated handling): '+str(missing))
    return pd.DataFrame({
        'time_local':target,
        'historical_source_year':int(source_year),
        'solar_reference_capacity_kwp':float(s.pv_capacity_kwp.iloc[0]),
        'analogue_solar_generation_kWh':mapped.to_numpy(float),
    })


def hourly_energy_balance(solar_analogue:pd.DataFrame,household_hourly:pd.DataFrame,*, pv_capacity_kwp:float, demand_multiplier:float=1.0) -> pd.DataFrame:
    if not np.isfinite(pv_capacity_kwp) or pv_capacity_kwp<0 or pv_capacity_kwp>1000:
        raise ValueError('PV capacity must be 0-1000 kWp')
    if not np.isfinite(demand_multiplier) or not 0<demand_multiplier<=10:
        raise ValueError('Demand multiplier must be in (0,10]')
    s = _validate_hourly(solar_analogue, 'Mapped Solar','analogue_solar_generation_kWh')
    h = _validate_hourly(household_hourly, 'Household','estimated_demand_kWh')
    merged = h[['time_local','estimated_demand_kWh']].merge(
        s[['time_local','analogue_solar_generation_kWh','solar_reference_capacity_kwp']],
        on='time_local',how='left',validate='one_to_one',indicator=True)
    if not merged['_merge'].eq('both').all() or merged.analogue_solar_generation_kWh.isna().any():
        raise ValueError('Solar and demand hours do not fully align')
    if merged.solar_reference_capacity_kwp.nunique()!=1 or merged.solar_reference_capacity_kwp.iloc[0]<=0:
        raise ValueError('Invalid source kWp capacity')
    merged['demand_kWh']=merged['estimated_demand_kWh']*float(demand_multiplier)
    merged['solar_kWh']=merged['analogue_solar_generation_kWh']*(pv_capacity_kwp/merged.solar_reference_capacity_kwp)
    demand=merged.demand_kWh.to_numpy(float)
    solar=merged.solar_kWh.to_numpy(float)
    merged['solar_self_used_kWh']=np.minimum(demand,solar)
    merged['grid_import_kWh']=np.maximum(demand-solar,0)
    merged['unused_solar_kWh']=np.maximum(solar-demand,0)
    merged['without_solar_grid_kWh']=demand
    merged['pv_capacity_kwp']=float(pv_capacity_kwp)
    merged['demand_multiplier']=float(demand_multiplier)
    merged['month']=merged.time_local.dt.to_period('M').dt.to_timestamp()
    for left,right in ((demand, merged.solar_self_used_kWh.to_numpy()+merged.grid_import_kWh.to_numpy()),
                       (solar,merged.solar_self_used_kWh.to_numpy()+merged.unused_solar_kWh.to_numpy())):
        if not np.allclose(left,right,atol=1e-9,rtol=1e-10):
            raise AssertionError('Hourly energy balance does not conserve energy')
    return merged.drop(columns=['_merge'])


def aggregate_energy_balance(hourly:pd.DataFrame, *, freq: str='monthly') -> pd.DataFrame:
    if freq not in ('monthly','total'): raise ValueError('freq must be monthly or total')
    values=['demand_kWh','solar_kWh','solar_self_used_kWh','grid_import_kWh','unused_solar_kWh','without_solar_grid_kWh']
    if freq=='monthly':
        group = hourly.groupby('month',as_index=False).agg(**{x:(x,'sum') for x in values},observed_hours=('time_local','size'))
        group['expected_hours']=group.month.dt.days_in_month*24
        if not group.observed_hours.eq(group.expected_hours).all():
            raise AssertionError('Monthly aggregation has incomplete hours')
    else:
        group=pd.DataFrame([{**{x:float(hourly[x].sum()) for x in values},'observed_hours':len(hourly)}])
    group['solar_sufficiency_pct']=np.where(group.demand_kWh>0,100*group.solar_self_used_kWh/group.demand_kWh,np.nan)
    group['grid_dependency_pct']=np.where(group.demand_kWh>0,100*group.grid_import_kWh/group.demand_kWh,np.nan)
    group['solar_self_consumption_pct']=np.where(group.solar_kWh>0,100*group.solar_self_used_kWh/group.solar_kWh,np.nan)
    group['self_consumption_kWh']=group.solar_self_used_kWh
    return group


def _eei_rate_sen(monthly_kwh:float)->float:
    if monthly_kwh<=0:return 0.0
    for maximum,rate in EEI_SEN_BY_MAX_KWH:
        if monthly_kwh<=maximum:return float(rate)
    return 0.0


def protected_limit_kwh(month:pd.Timestamp)->float:
    m=pd.Timestamp(month)
    # Announced temporary protection expansion for September--December 2026.
    return 800.0 if pd.Timestamp('2026-09-01')<=m<=pd.Timestamp('2026-12-01') else 600.0


def indicative_domestic_general_bill(monthly_grid_kwh:float, month:pd.Timestamp,
                                     *, include_eei:bool=True) -> dict:
    """RP4 base-charge comparison ONLY, excludes AFA/SST/KWTBB and export credit.

    All kWh use the higher 37.03-sen energy rate when a billing month >1500.
    EEI is a full-month consumption-band discount (not a marginal block).
    """
    q=float(monthly_grid_kwh)
    if not np.isfinite(q) or q<0:raise ValueError('Monthly grid import must be finite and nonnegative')
    date=pd.Timestamp(month)
    if date<pd.Timestamp('2025-07-01') or date>pd.Timestamp('2027-12-01'):
        raise ValueError('This tariff reference is valid only July 2025-Dec 2027')
    energy=q*(0.2703 if q<=1500 else 0.3703)
    capacity=q*0.0455
    network=q*0.1285
    retail=10.0 if q>protected_limit_kwh(date) else 0.0
    eei=q*_eei_rate_sen(q)/100 if include_eei else 0.0
    estimated_base=max(0.0,energy+capacity+network+retail-eei)
    return {
        'energy_charge_RM':energy,'capacity_charge_RM':capacity,
        'network_charge_RM':network,'retail_charge_RM':retail,
        'eei_rebate_RM':eei,'estimated_base_charges_RM':estimated_base,
        'monthly_protection_threshold_kWh':protected_limit_kwh(date),
        'afa_included':False,'sst_included':False,'kwtbb_included':False,
        'export_credit_RM':0.0,
    }


def calculate_monthly_costs(monthly:pd.DataFrame, *, include_eei:bool=True)->pd.DataFrame:
    out=monthly.copy()
    records=[]
    for rec in out.itertuples(index=False):
        without=indicative_domestic_general_bill(rec.demand_kWh,rec.month,include_eei=include_eei)
        withpv=indicative_domestic_general_bill(rec.grid_import_kWh,rec.month,include_eei=include_eei)
        records.append({
            'month':rec.month,
            'without_solar_base_RM':without['estimated_base_charges_RM'],
            'with_solar_base_RM':withpv['estimated_base_charges_RM'],
            'indicative_base_savings_RM':without['estimated_base_charges_RM']-withpv['estimated_base_charges_RM'],
            'without_solar_EEI_rebate_RM':without['eei_rebate_RM'],
            'with_solar_EEI_rebate_RM':withpv['eei_rebate_RM'],
            'with_solar_retail_charge_RM':withpv['retail_charge_RM'],
            'protection_threshold_kWh':withpv['monthly_protection_threshold_kWh'],
        })
    return out.merge(pd.DataFrame(records),on='month',validate='one_to_one')


def _uniform_hourly(monthly:pd.DataFrame)->pd.DataFrame:
    pieces=[]
    for item in monthly.itertuples():
        dates=pd.date_range(item.month, item.month+pd.offsets.MonthBegin(1),freq='h',inclusive='left')
        pieces.append(pd.DataFrame({'time_local':dates,'estimated_demand_kWh':float(item.predicted_kwh)/len(dates)}))
    return pd.concat(pieces,ignore_index=True)


def compare_scenarios(solar_reference:pd.DataFrame,monthly_forecast:pd.DataFrame,household_hourly:pd.DataFrame,
                      *, pv_capacities:Sequence[float]=(0,2,4,6,8), demand_multipliers:Sequence[float]=(0.8,1,1.2),
                      profile_types:Sequence[str]=('weekday_hour','uniform'),source_year:int=2023)->pd.DataFrame:
    """Run many planning assumptions while reusing frozen ML outputs."""
    if not pv_capacities or not demand_multipliers or not profile_types:
        raise ValueError('At least one scenario in each dimension required')
    scenario_rows=[]
    seen=set()
    for profile in profile_types:
        if profile not in ('weekday_hour','uniform'):raise ValueError(f'Unknown profile: {profile}')
        hh=household_hourly if profile=='weekday_hour' else _uniform_hourly(monthly_forecast)
        mapped=map_historical_analogue(solar_reference,hh.time_local,source_year=source_year)
        for scale in demand_multipliers:
            for pv in pv_capacities:
                key=(profile,float(scale),float(pv))
                if key in seen:raise ValueError('Duplicate scenario')
                seen.add(key)
                h=hourly_energy_balance(mapped,hh,pv_capacity_kwp=pv,demand_multiplier=scale)
                m=calculate_monthly_costs(aggregate_energy_balance(h))
                total=aggregate_energy_balance(h,freq='total').iloc[0]
                scenario_rows.append({
                    'profile_type':profile,'demand_multiplier':float(scale),
                    'pv_capacity_kwp':float(pv),'forecast_start_month':str(m.month.min().date()),
                    'forecast_end_month':str(m.month.max().date()),
                    'hourly_records':len(h),'demand_kWh':float(total.demand_kWh),
                    'solar_kWh':float(total.solar_kWh),
                    'solar_self_used_kWh':float(total.solar_self_used_kWh),
                    'grid_import_kWh':float(total.grid_import_kWh),
                    'unused_solar_kWh':float(total.unused_solar_kWh),
                    'solar_sufficiency_pct':float(total.solar_sufficiency_pct),
                    'grid_dependency_pct':float(total.grid_dependency_pct),
                    'solar_self_consumption_pct':float(total.solar_self_consumption_pct) if np.isfinite(total.solar_self_consumption_pct) else np.nan,
                    'without_solar_base_RM':float(m.without_solar_base_RM.sum()),
                    'with_solar_base_RM':float(m.with_solar_base_RM.sum()),
                    'indicative_base_savings_RM':float(m.indicative_base_savings_RM.sum()),
                    'weather_basis':f'{source_year} historical weather analogue',
                    'cost_scope':'RP4 indicative base tariff incl EEI; excluding AFA/SST/KWTBB/export credit'
                })
    return pd.DataFrame(scenario_rows)


def short_term_forecast_matching(root:str|Path,household_hourly:pd.DataFrame,*,site_id:str='kuala_lumpur', pv_capacity_kwp:float=4.0) -> dict|None:
    """Optional partial-period real forecast-weather solar, without yearly extrapolation."""
    solar_csv=Path(root)/'outputs/solar_weather_pipeline_v1/forecast'/site_id/f'forecast_{site_id}_hourly.csv'
    if not solar_csv.is_file():return None
    sf=_validate_hourly(pd.read_csv(solar_csv),'Short-term Solar','solar_generation_kWh')
    if sf.pv_capacity_kwp.nunique()!=1 or float(sf.pv_capacity_kwp.iloc[0])<=0:
        raise ValueError('Forecast source kWp invalid')
    sf['solar_kWh']=sf.solar_generation_kWh*(pv_capacity_kwp/float(sf.pv_capacity_kwp.iloc[0]))
    hh=_validate_hourly(household_hourly,'Household','estimated_demand_kWh')
    join=sf[['time_local','solar_kWh']].merge(hh[['time_local','estimated_demand_kWh']],on='time_local',how='inner',validate='one_to_one')
    if join.empty:return {'status':'NO_OVERLAP','forecast_hours':len(sf),'overlap_hours':0,'hourly':pd.DataFrame()}
    join['solar_self_used_kWh']=np.minimum(join.solar_kWh,join.estimated_demand_kWh)
    join['grid_import_kWh']=np.maximum(join.estimated_demand_kWh-join.solar_kWh,0.0)
    join['unused_solar_kWh']=np.maximum(join.solar_kWh-join.estimated_demand_kWh,0.0)
    return {'status':'PARTIAL_HORIZON_ONLY','forecast_hours':len(sf),'overlap_hours':len(join),'hourly':join}


def save_energy_outputs(out_dir: str|Path, hourly:pd.DataFrame, monthly:pd.DataFrame,
                       scenario_table:pd.DataFrame, meta:dict, near_term:dict|None=None)->dict:
    out=Path(out_dir);out.mkdir(parents=True,exist_ok=True)
    paths={}
    for stem,frame in [('hourly_energy_balance',hourly),('monthly_energy_analysis',monthly),('scenario_comparison',scenario_table)]:
        p=out/f'{stem}.csv';frame.to_csv(p,index=False);paths[stem]=str(p)
    if near_term is not None and not near_term['hourly'].empty:
        p=out/'near_term_partial_matching.csv';near_term['hourly'].to_csv(p,index=False);paths['near_term_partial_matching']=str(p)
    p=out/'energy_analysis_manifest.json'
    p.write_text(json.dumps({**meta,'paths':paths},indent=2,default=str),encoding='utf8');paths['manifest']=str(p)
    return paths
