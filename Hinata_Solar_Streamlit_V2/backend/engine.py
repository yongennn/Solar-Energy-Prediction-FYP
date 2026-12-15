"""Adapter from the unchanged frozen FYP pipelines to Hinata's existing UI.

Legacy backend modules remain archived on disk, but are never imported here.
"""
from __future__ import annotations
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import sys
import warnings
import numpy as np
import pandas as pd

def find_fyp_root():
    """Locate finalized sources independently of dashboard nesting and cwd."""
    required = ('energy_inference.py', 'solar_weather_pipeline.py',
                'household_demand_pipeline.py', 'energy_analysis_pipeline.py')
    for parent in Path(__file__).resolve().parents:
        if all((parent / name).is_file() for name in required):
            return parent
    raise FileNotFoundError('Cannot locate finalized FYP pipelines above ' + str(Path(__file__).resolve()))

FYP_ROOT = find_fyp_root()
if str(FYP_ROOT) not in sys.path:
    sys.path.insert(0, str(FYP_ROOT))
import energy_inference as inference
import household_demand_pipeline as household
import solar_weather_pipeline as weather
import energy_analysis_pipeline as analysis
from . import billing

METHOD = 'History-adaptive monthly ML + Ausgrid estimated hourly profile'
COST_SCOPE = 'Indicative base charges + EEI; excludes AFA, SST, KWTBB and export credits'
PROFILE = Path('outputs/ausgrid_qa_v2/step06_next12_month_input/next12_population_hourly_shape.csv')

@dataclass(frozen=True)
class Settings:
    site_id: str
    capacity_kwp: float
    bills: tuple[tuple[str, float], ...]
    last_bill_month: str
    pattern: str = 'reference'
    installation_rm: float = 15000.
    maintenance_rm: float = 200.
    lifetime_years: int = 25
    tariff: str = 'Domestic General'
    programme: str = 'SELCO'
    inverter_kwac: float | None = None
    atap_eligible: bool = False
    atap_start_month: str | None = None

def locations():
    return {key:value['name'] for key,value in weather.SITES.items()}

def _path(root, relative):
    result = (root / relative).resolve()
    if not result.is_relative_to(root.resolve()):
        raise ValueError('Source path escapes the FYP root')
    return result

def _stamp(path):
    if not path.is_file():
        raise FileNotFoundError(f'Required finalized source unavailable: {path}')
    stat=path.stat()
    return (str(path.resolve()),stat.st_size,stat.st_mtime_ns)

def model_revision(root=FYP_ROOT):
    root=Path(root)
    paths=[]
    for name in ['solar','household']:
        file=root/f'outputs/final_model_bundle/{name}_model_manifest.json'
        _stamp(file)
        meta=json.loads(file.read_text(encoding='utf-8'))
        paths.append(file)
        if name=='solar':
            if meta.get('random_forest_weight')!=.75 or meta.get('extra_trees_weight')!=.25:
                raise ValueError('Solar ensemble weights differ from the frozen contract')
            paths.extend(_path(root,p) for p in meta['models'].values())
        else:
            if set(meta['models'])!={'1','6','12'}:
                raise ValueError('Final household manifest must contain only 1, 6 and 12 months')
            paths.extend(_path(root,v['path']) for v in meta['models'].values())
    return tuple(_stamp(p) for p in paths)

@lru_cache(maxsize=2)
def _models(root_string, revision):
    from sklearn.exceptions import InconsistentVersionWarning
    with warnings.catch_warnings():
        warnings.simplefilter('error',InconsistentVersionWarning)
        solar,sm=inference.load_solar_models(Path(root_string))
        demand,hm=inference.load_household_models(Path(root_string))
    return solar,demand,sm,hm

def model_resources(root=FYP_ROOT):
    root=Path(root)
    return _models(str(root.resolve()),model_revision(root))

def validate_settings(s, now=None):
    if s.site_id not in locations(): raise ValueError('Choose one of the eight supported cities')
    if not np.isfinite(s.capacity_kwp) or not 0<=s.capacity_kwp<=30: raise ValueError('PV capacity must be 0–30 kWp')
    if len(s.bills) not in (1,6,12): raise ValueError('Provide exactly 1, 6 or 12 consecutive monthly bills; 3-month mode is unsupported')
    labels=[str(p) for p,_ in s.bills]
    try:
        months=pd.PeriodIndex(labels,freq='M')
        last=pd.Period(s.last_bill_month,freq='M')
    except Exception as exc: raise ValueError('Bill months must use YYYY-MM') from exc
    if labels!=[str(p) for p in months] or str(last)!=s.last_bill_month:
        raise ValueError('Bill month labels must use YYYY-MM')
    expected=pd.period_range(end=last,periods=len(s.bills),freq='M')
    if not months.equals(expected): raise ValueError('Bills must be unique, consecutive and oldest to newest, ending at the last bill month')
    current=pd.Period((now or datetime.now(ZoneInfo('Asia/Kuala_Lumpur'))).strftime('%Y-%m'),freq='M')
    if last>=current: raise ValueError('Only fully completed historical calendar months may be entered')
    billing.validate_programme(s)
    if s.programme == 'Solar ATAP' and pd.Period(s.atap_start_month, freq='M') > last+1:
        raise ValueError('ATAP commencement must be on or before the first assessment month')
    values=np.array([v for _,v in s.bills],dtype=float)
    if not np.isfinite(values).all() or (values<1).any() or (values>10000).any():
        raise ValueError('Every bill must be finite and between 1 and 10,000 kWh')
    if s.pattern not in ('reference','daytime_tilt','evening_tilt'): raise ValueError('Unknown usage scenario')
    if not np.isfinite([s.installation_rm,s.maintenance_rm]).all() or min(s.installation_rm,s.maintenance_rm)<0:
        raise ValueError('Installation and maintenance costs must be finite and nonnegative')
    if not isinstance(s.lifetime_years,int) or not 1<=s.lifetime_years<=50: raise ValueError('Lifetime must be 1–50 integer years')
    return values

def source_revision(s, root=FYP_ROOT):
    """Cheap preflight on every navigation; missing files invalidate old results."""
    root=Path(root)
    revision=list(model_revision(root))
    revision.extend(_stamp(path) for path in [Path(__file__), Path(billing.__file__), billing.POLICY_FILE])
    revision.append(_stamp(root/PROFILE))
    for name in ['energy_inference.py','solar_weather_pipeline.py','household_demand_pipeline.py','energy_analysis_pipeline.py']:
        revision.append(_stamp(root/name))
    directory=root/'outputs/solar_weather_pipeline_v1/historical'/s.site_id
    for suffix in ['features.csv','run_manifest.json']:
        path=directory/f'historical_{s.site_id}_{suffix}'
        revision.append(_stamp(path) if path.is_file() else (str(path),None,None))
    return tuple(revision)

def validate_provenance(meta,site,mode):
    if meta.get('mode')!=mode or meta.get('site_id')!=site or meta.get('frozen_model_changed') is not False:
        raise ValueError('Solar archive provenance is not the finalized frozen source for this city/mode')
    api=meta.get('api',{})
    params=api.get('params',{})
    expected=weather._params(mode,site,'2023-01-01' if mode=='historical' else None,'2023-12-31' if mode=='historical' else None,7)
    if api.get('request_url')!=weather.API_URLS[mode] or any(params.get(k)!=v for k,v in expected.items()):
        raise ValueError('Solar archive weather source, orientation, units or year differs from the frozen contract')
    if any(api.get('api_hourly_units',{}).get(k)!=v for k,v in weather.EXPECTED_UNITS.items()):
        raise ValueError('Solar archive returned weather units do not match the trained features')
    if meta.get('gtI_azimuth_training_degrees')!=180 or meta.get('target_is_pvgis_simulated') is not True:
        raise ValueError('Solar archive orientation/target provenance is incompatible')

def _verified_features(frame,site):
    required={'time_local','site_id',*inference.SOLAR_FEATURES}
    if not required.issubset(frame): raise ValueError('Solar weather archive is missing required features')
    frame=frame.copy()
    frame['time_local']=pd.to_datetime(frame.time_local)
    if frame.time_local.dt.tz is not None:
        frame['time_local']=frame.time_local.dt.tz_convert(weather.TIMEZONE).dt.tz_localize(None)
    expected=pd.date_range('2023-01-01','2024-01-01',freq='h',inclusive='left')
    if not np.array_equal(frame.time_local.to_numpy(),expected.to_numpy()): raise ValueError('Historical source must contain every 2023 local hour exactly once, in order')
    if frame.site_id.nunique()!=1 or frame.site_id.iloc[0]!=site: raise ValueError('Solar city mismatch')
    for column,value in [('latitude',weather.SITES[site]['lat']),('longitude',weather.SITES[site]['lon'])]:
        if not np.allclose(frame[column],value): raise ValueError('Solar location coordinates mismatch')
    engineered=weather.engineer_solar_features(frame)
    for column in ['hour_sin','hour_cos','doy_sin','doy_cos']:
        if not np.allclose(frame[column],engineered[column],atol=1e-7): raise ValueError('Archived cyclic solar features mismatch')
    if not np.isfinite(frame[inference.SOLAR_FEATURES].to_numpy(float)).all(): raise ValueError('Non-finite solar weather')
    if (frame[['shortwave_radiation','global_tilted_irradiance','wind_speed_10m']]<0).any().any() or not frame.cloud_cover.between(0,100).all(): raise ValueError('Invalid radiation, wind or cloud values')
    return frame

@lru_cache(maxsize=16)
def _solar_reference(root_string, site, revision):
    root=Path(root_string)
    solar,_,_,_=model_resources(root)
    directory=root/'outputs/solar_weather_pipeline_v1/historical'/site
    fp=directory/f'historical_{site}_features.csv'
    mp=directory/f'historical_{site}_run_manifest.json'
    if fp.is_file() or mp.is_file():
        if not (fp.is_file() and mp.is_file()): raise FileNotFoundError('Incomplete historical archive: both weather features and provenance manifest are required')
        meta=json.loads(mp.read_text(encoding='utf-8'))
        validate_provenance(meta,site,'historical')
        features=_verified_features(pd.read_csv(fp),site)
        source='Verified 2023 weather-feature archive; current manifest-selected RF–ET inference'
    else:
        # Separate dashboard cache only; never overwrite frozen research outputs.
        raw,provenance=weather.fetch_weather(site,'historical',root/'Hinata_Solar_Streamlit_V2/.cache/weather',start_date='2023-01-01',end_date='2023-12-31')
        features=_verified_features(weather.engineer_solar_features(raw),site)
        meta={'api':provenance}
        source='2023 ERA5 historical weather retrieved using frozen training parameters'
    reference=weather.predict_solar_energy(features,1.,solar)['hourly']
    if not reference.loc[features.global_tilted_irradiance.le(1).to_numpy(),'solar_generation_kWh'].eq(0).all(): raise AssertionError('Nighttime solar output must be zero')
    return reference,{'source':source,'historical_year':2023,'site_id':site,'orientation':'tilt=10°, Open-Meteo azimuth=180° (north)','api':meta['api']}

def solar_reference(s,root=FYP_ROOT):
    return _solar_reference(str(Path(root).resolve()),s.site_id,source_revision(s,root))

def apply_pattern(hourly,pattern):
    frame=hourly.copy()
    if pattern=='reference': return frame
    hours=frame.time_local.dt.hour
    active=hours.between(9,16) if pattern=='daytime_tilt' else hours.between(18,23)
    weights=np.where(active,1.8,.8)
    totals=frame.groupby('month').estimated_demand_kWh.transform('sum')
    frame['estimated_demand_kWh']*=weights
    denom=frame.groupby('month').estimated_demand_kWh.transform('sum')
    frame['estimated_demand_kWh']*=np.divide(totals,denom,out=np.zeros(len(frame)),where=denom.to_numpy()!=0)
    if not np.allclose(frame.groupby('month').estimated_demand_kWh.sum(),hourly.groupby('month').estimated_demand_kWh.sum()): raise AssertionError('Usage scenario changed monthly ML totals')
    return frame

def balance_result(mapped,demand,s,capacity=None,multiplier=1.):
    h=analysis.hourly_energy_balance(mapped,demand,pv_capacity_kwp=s.capacity_kwp if capacity is None else capacity,demand_multiplier=multiplier)
    m=analysis.aggregate_energy_balance(h)
    supported=m.month.between(pd.Timestamp('2025-07-01'),pd.Timestamp('2027-12-01')).all()
    warning=None
    if supported:
        try:
            m=billing.monthly_costs(h,m,s,analysis,capacity_kwp=s.capacity_kwp if capacity is None else capacity)
        except ValueError as exc:
            if 'calendar unavailable' not in str(exc):
                raise
            supported=False
            warning=str(exc) + '. Energy results remain available; financial values are withheld.'
    else:
        warning='Financial estimates omitted: at least one forecast month is outside the supported July 2025–December 2027 tariff window. Energy results remain available.'
    if not supported:
        for col in ['without_solar_base_RM','with_solar_base_RM','indicative_base_savings_RM',
                    'export_eligible_kwh','export_credit_rm','export_ineligible_kwh','maq_kwh']:
            m[col]=np.nan
    a=analysis.aggregate_energy_balance(h,freq='total').iloc[0].to_dict()
    aliases={'demand_kWh':'demand_kwh','solar_kWh':'solar_kwh','solar_self_used_kWh':'self_consumed_kwh','grid_import_kWh':'grid_import_kwh','unused_solar_kWh':'surplus_kwh'}
    m=m.rename(columns={**aliases,'without_solar_base_RM':'without_bill_rm','with_solar_base_RM':'with_bill_rm','indicative_base_savings_RM':'monthly_savings_rm'})
    h=h.rename(columns={**aliases,'time_local':'timestamp_local'})
    a.update({v:a[k] for k,v in aliases.items()})
    gross=float(m.monthly_savings_rm.sum()) if supported else None
    net=gross-s.maintenance_rm if supported else None
    a.update(without_bill_rm=float(m.without_bill_rm.sum()) if supported else None,
        with_bill_rm=float(m.with_bill_rm.sum()) if supported else None,annual_bill_savings_rm=gross,
        net_annual_savings_rm=net,simple_payback_years=s.installation_rm/net if supported and net>0 else None,
        net_lifetime_savings_rm_undiscounted=net*s.lifetime_years-s.installation_rm if supported else None,
        financial_available=bool(supported),financial_warning=warning,cost_scope=billing.limitations(s),
        tariff=s.tariff,programme=s.programme,
        annual_export_eligible_kwh=float(m.export_eligible_kwh.sum()) if supported else None,
        annual_export_credit_rm=float(m.export_credit_rm.sum()) if supported else None,
        annual_ineligible_surplus_kwh=float(m.export_ineligible_kwh.sum()) if supported else None,
        financial_provisional=s.tariff=='Domestic ToU' or s.programme=='Solar ATAP',
        monthly_financial_records=m.to_dict('records'))
    a.update(billing.investment(a,s))
    return h,m,a

def assess(s, root=FYP_ROOT):
    values=validate_settings(s)
    root=Path(root)
    revision=source_revision(s,root)
    _,models,sm,hm=model_resources(root)
    # Never rebuild a population dataset on a dashboard request.
    profile=household.verify_hourly_shape(pd.read_csv(root/PROFILE))
    prediction=household.forecast_and_estimate(root,values,s.last_bill_month,population_shape=profile,household_models=models)
    demand=apply_pattern(prediction['hourly'],s.pattern)
    reference,provenance=solar_reference(s,root)
    if not np.isfinite(reference.solar_generation_kWh.to_numpy(float)).all() or reference.solar_generation_kWh.sum()<=0:
        raise ValueError('The full-year solar reference contains no valid positive generation. Assessment is blocked; verify the weather features and selected solar models instead of treating this as a no-solar household.')
    mapped=analysis.map_historical_analogue(reference,demand.time_local,source_year=2023)
    h,m,a=balance_result(mapped,demand,s)
    a.update(site_id=s.site_id,capacity_kwp=s.capacity_kwp,weather_year=2023,
        forecast_start=str(m.month.min().date()),forecast_end=str((m.month.max()+pd.offsets.MonthEnd(0)).date()),
        household_method=METHOD,household_pattern=s.pattern,
        electricity_input_assumptions=f'{len(s.bills)} consecutive observed bills → 12 future monthly ML predictions; Ausgrid profile estimates hourly timing.',
        solar_data_mode='FROZEN_RF_ET_HISTORICAL_ANALOGUE',solar_provenance=provenance,
        algorithm=hm['models'][str(len(s.bills))]['algorithm'],annual_anchor_weight=hm['models'][str(len(s.bills))]['annual_anchor_weight'])
    scenarios=[]
    for capacity in sorted(set([0.,2.,3.,4.,5.,6.,s.capacity_kwp])):
        _,_,r=balance_result(mapped,demand,s,capacity=capacity)
        scenarios.append({'Capacity kWp':capacity,'Solar kWh':r['solar_kwh'],'Grid kWh':r['grid_import_kwh'],'Surplus kWh':r['surplus_kwh'],'Annual bill savings RM':r['annual_bill_savings_rm'],'Grid dependency %':r['grid_dependency_pct'], 'Eligible exports kWh':r['annual_export_eligible_kwh'], 'Export credits RM':r['annual_export_credit_rm'], 'Cost without solar RM':r['without_bill_rm'], 'Cost with solar RM':r['with_bill_rm'], 'Payback years':r['simple_payback_years'], 'Tariff':s.tariff, 'Programme':s.programme})
    consumption=[]
    # These sensitivity levels are explicit scalings, NOT new model forecasts.
    total=float(prediction['monthly'].predicted_kwh.sum())
    for level in [300.,500.,750.,1000.]:
        factor=level*12/total
        if not 0<factor<=10:
            consumption.append({'Average monthly demand kWh':level,'Demand multiplier':factor,'Status':'Unavailable: outside the frozen analysis multiplier range (0, 10]'})
            continue
        _,_,r=balance_result(mapped,demand,s,multiplier=factor)
        consumption.append({'Average monthly demand kWh':level,'Demand multiplier':factor,'Annual demand kWh':r['demand_kwh'],'Grid dependency %':r['grid_dependency_pct'],'Annual bill without solar RM':r['without_bill_rm'],'Annual bill with solar RM':r['with_bill_rm'],'Annual savings RM':r['annual_bill_savings_rm'], 'Export credits RM':r['annual_export_credit_rm'], 'Tariff':s.tariff, 'Programme':s.programme})
    a['capacity_scenarios']=pd.DataFrame(scenarios)
    a['consumption_scenarios']=pd.DataFrame(consumption)
    a['monthly_prediction']=prediction['monthly']
    # Verify no source changed while the assessment was being computed.
    if revision!=source_revision(s,root): raise RuntimeError('Source files changed during assessment; analyse again')
    return h,m,a

def short_term(site,capacity,root=FYP_ROOT,force_refresh=False):
    """Explicit refresh only; never part of annual planning assessment."""
    root=Path(root)
    solar,_,_,_=model_resources(root)
    raw,meta=weather.fetch_weather(site,'forecast',root/'Hinata_Solar_Streamlit_V2/.cache/weather',forecast_days=7,force_refresh=force_refresh)
    params=meta.get('params',{})
    if params!=weather._params('forecast',site,None,None,7) or meta.get('request_url')!=weather.API_URLS['forecast']:
        raise ValueError('Forecast weather model/request contract has changed')
    age=(datetime.now(ZoneInfo('UTC'))-datetime.fromisoformat(meta['retrieved_at_utc'])).total_seconds()/60
    if not 0<=age<=30: raise ValueError('Forecast weather cache is stale; refresh is required')
    result=weather.predict_solar_energy(weather.engineer_solar_features(raw),max(capacity,1e-9),solar)['hourly']
    if capacity==0: result['solar_generation_kWh']=0.
    return result,meta

def evidence_sources(root=FYP_ROOT):
    root=Path(root)
    return {
      'Solar V2 · 2023 seen/unseen metrics':root/'outputs/solar_et_tuning_v2/et_tuned_2023_metrics.csv',
      'Household 06B · unanchored selected vs baseline':root/'outputs/ausgrid_qa_v2/step06_next12_month_input/next12_baseline_vs_selected.csv',
      'Household 06C · annual anchoring diagnostics':root/'outputs/ausgrid_qa_v2/step06_next12_month_input/step06_annual_anchor_diagnostics/annual_anchoring_diagnostic_metrics.csv',
    }
