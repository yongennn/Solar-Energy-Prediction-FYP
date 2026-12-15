"""11ABC — Reusable household-demand backend for the residential solar FYP.

11A: load the frozen 09/06B household models; forecast 12 monthly totals from
     exactly 1, 6, or 12 consecutive observed calendar-month bills.
11B: use the documented 06B development-only, pre-Jul-2012 population
     weekday-by-hour (7 x 24) Ausgrid shape. Never fit on test homes.
11C: distribute each ML-predicted monthly total over the month in local clock
     hours, preserving EVERY monthly energy total exactly (within float error).

No model training here. The hours are an estimated behavioural load profile,
not independent ML predictions and not measured Malaysian household demand.

Existing files expected under the FYP root:
 outputs/final_model_bundle/household_model_manifest.json + three joblib models
 outputs/ausgrid_qa_v2/step06_next12_month_input/next12_population_hourly_shape.csv
 OR the original Ausgrid parquet and eligible-customer list for reconstruction.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import math
import numpy as np
import pandas as pd

from energy_inference import load_household_models, predict_household, HOUSEHOLD_ANCHOR

PROFILE_SOURCE = Path('outputs/ausgrid_qa_v2/step06_next12_month_input/next12_population_hourly_shape.csv')
INTEGRATION_OUT = Path('outputs/household_integration_v1')
TRAIN_CUTOFF = pd.Timestamp('2012-07-01')
MIN_MONTH_COVERAGE = 0.95
SEED = 42
SUPPORTED_HISTORY = (1, 6, 12)


def verify_hourly_shape(shape: pd.DataFrame) -> pd.DataFrame:
    """Check each of the 168 weekday x hour reference weights once."""
    if not {'weekday', 'hour', 'weight'}.issubset(shape.columns):
        raise ValueError("Hourly profile requires columns ['weekday','hour','weight']")
    shape = shape[['weekday', 'hour', 'weight']].copy()
    for col in ('weekday', 'hour', 'weight'):
        shape[col] = pd.to_numeric(shape[col], errors='raise')
    if not np.isfinite(shape.to_numpy(float)).all():
        raise ValueError('Hourly profile includes missing or infinite values')
    if (shape[['weekday','hour']] % 1).to_numpy().any():
        raise ValueError('Weekday and hour must be integer keys')
    shape[['weekday','hour']] = shape[['weekday','hour']].astype(int)
    if ((shape.weekday < 0) | (shape.weekday > 6)).any():
        raise ValueError('Weekday must range 0 (Mon) to 6 (Sun)')
    if ((shape.hour < 0) | (shape.hour > 23)).any():
        raise ValueError('Hour must range 0 to 23')
    if (shape.weight < 0).any() or not np.any(shape.weight > 0):
        raise ValueError('Reference weights must be nonnegative and have positive sum')
    if len(shape) != 168 or shape.duplicated(['weekday','hour']).any():
        raise ValueError('Expected exactly 168 unique weekday x hour combinations')
    expected = pd.MultiIndex.from_product([range(7),range(24)], names=['weekday','hour'])
    observed = pd.MultiIndex.from_frame(shape[['weekday','hour']])
    if not expected.difference(observed).empty:
        raise ValueError('Incomplete weekday-hour grid')
    return shape.sort_values(['weekday','hour']).reset_index(drop=True)


def rebuild_06b_population_profile(root: str | Path) -> pd.DataFrame:
    """Fallback, ONLY when the old 06B shape CSV is missing.

    Recreates original 06B: development customers from deterministic 80/20
    customer split, 2010-07..2012-06 hourly records, valid calendar-month
    target >=95% coverage, per-record kWh / coverage-adjusted month total,
    then mean within each weekday and hour. Test customers are excluded.

    Memory use may be substantial on the original multi-year parquet. Prefer
    loading the verified archived 06B shape rather than rebuilding.
    """
    try:
        import duckdb
    except ImportError as exc:
        raise ImportError('Install duckdb to rebuild the archived 06B shape') from exc
    root = Path(root)
    qa = root/'outputs'/'ausgrid_qa_v2'
    data = qa/'ausgrid_hourly_model_ready_v2.parquet'
    eligible = qa/'eligible_customer_ids_v2.csv'
    for p in (data, eligible):
        if not p.is_file():
            raise FileNotFoundError(f'Cannot rebuild archived 06B shape: missing {p}')
    ids = pd.read_csv(eligible, dtype={'customer_id':str}).customer_id.astype(str).str.strip().unique()
    # Original 06B split is based on all customer IDs with any usable
    # 2010-07..2013-06 hourly records (NOT simply the eligible CSV order).
    con = duckdb.connect()
    try:
        con.register('ids', pd.DataFrame({'customer_id':ids}))
        all_homes_df = con.execute("""
            SELECT DISTINCT CAST(p.customer_id AS VARCHAR) AS customer_id
            FROM read_parquet(?) p INNER JOIN ids i
              ON CAST(p.customer_id AS VARCHAR)=i.customer_id
            WHERE p.household_demand_kwh IS NOT NULL
              AND p.household_demand_kwh>=0
              AND p.timestamp >= TIMESTAMP '2010-07-01'
              AND p.timestamp < TIMESTAMP '2013-07-01'
            ORDER BY 1
        """,[str(data)]).df()
        all_homes = np.sort(all_homes_df.customer_id.to_numpy())
        if len(all_homes) == 0:
            raise ValueError('No usable eligible households in Ausgrid parquet')
        permutation = np.random.default_rng(SEED).permutation(all_homes)
        n_test = max(1, int(np.ceil(0.20 * len(permutation))))
        development = set(permutation[n_test:])
        con.register('dev_ids',pd.DataFrame({'customer_id':sorted(development)}))
        df = con.execute("""
            SELECT CAST(p.customer_id AS VARCHAR) AS customer_id,
                   CAST(p.timestamp AS TIMESTAMP) AS timestamp,
                   CAST(p.household_demand_kwh AS DOUBLE) AS kwh
            FROM read_parquet(?) p INNER JOIN dev_ids d
              ON CAST(p.customer_id AS VARCHAR)=d.customer_id
            WHERE p.household_demand_kwh IS NOT NULL
              AND p.household_demand_kwh>=0
              AND p.timestamp >= TIMESTAMP '2010-07-01'
              AND p.timestamp < TIMESTAMP '2012-07-01'
            ORDER BY 1,2
        """,[str(data)]).df()
    finally:
        con.close()
    if df.empty:
        raise ValueError('No pre-origin development hours found for profile')
    df['timestamp'] = pd.to_datetime(df.timestamp)
    if df.duplicated(['customer_id','timestamp']).any():
        raise ValueError('Duplicate source hourly keys; inspect Ausgrid QA V2')
    df['month'] = df.timestamp.dt.to_period('M').dt.to_timestamp()
    monthly = (df.groupby(['customer_id','month'], sort=True)
               .agg(total_observed=('kwh','sum'),observed_hours=('kwh','size'))
               .reset_index())
    monthly['coverage'] = monthly.observed_hours/(monthly.month.dt.days_in_month*24)
    if (monthly.coverage > 1 + 1e-7).any():
        raise ValueError('Source month has >100% hourly coverage')
    monthly['monthly_kwh'] = monthly.total_observed/monthly.coverage
    monthly.loc[monthly.coverage<MIN_MONTH_COVERAGE,'monthly_kwh'] = np.nan
    valid_months = monthly[['customer_id','month','monthly_kwh']]
    profile_train = df.merge(valid_months, on=['customer_id','month'],how='left')
    profile_train = profile_train.loc[profile_train.monthly_kwh.gt(0)].copy()
    if profile_train.empty:
        raise ValueError('No valid positive monthly totals in reference period')
    profile_train['weekday'] = profile_train.timestamp.dt.dayofweek
    profile_train['hour'] = profile_train.timestamp.dt.hour
    profile_train['relative_load'] = profile_train.kwh/profile_train.monthly_kwh
    shape = (profile_train.groupby(['weekday','hour'],as_index=False).relative_load.mean()
             .rename(columns={'relative_load':'weight'}))
    return verify_hourly_shape(shape)


def load_or_build_population_shape(root: str | Path, *, force_rebuild: bool=False) -> tuple[pd.DataFrame,dict]:
    """Load trusted 06B archived population shape, or controlled fallback.

    The archive is used as-is (modulo numerical serialization precision), so
    the pipeline won't fit new models or expose Ausgrid test-household data.
    """
    root = Path(root)
    source = root/PROFILE_SOURCE
    if source.is_file() and not force_rebuild:
        shape = verify_hourly_shape(pd.read_csv(source))
        method = 'original_06B_archived_population_shape'
    else:
        shape = rebuild_06b_population_profile(root)
        method = 'reconstructed_06B_development_only_pre_forecast'
    provenance = {
        'source_path':str(source.resolve()) if method.startswith('original') else str((root/'outputs/ausgrid_qa_v2/ausgrid_hourly_model_ready_v2.parquet').resolve()),
        'source_method':method,
        'reference_source':'Ausgrid Australian households (NOT Malaysian measured demand)',
        'training_customer_scope':'original 06B development households, 80% deterministic split seed 42',
        'reference_time_window':'2010-07-01 through 2012-06-30 inclusive',
        'forecast_test_leakage':'test households excluded from population profile construction',
        'profile':'mean hourly kWh/month-kWh by weekday x hour (7*24 weights)',
        'month_normalization':'each destination month weights normalized to sum 1',
    }
    return shape, provenance


def estimate_hourly_demand(monthly_forecasts: pd.DataFrame,
                           population_shape: pd.DataFrame,
                           *, profile_type: str='weekday_hour') -> pd.DataFrame:
    """Estimate an hourly load curve, preserving each ML monthly kWh total.

    profile_type='uniform' is a distribution baseline, not an ML model.
    Output time_local is a *naive Malaysian local clock* for direct alignment
    with the same convention in Solar 10ABC's time_local field.
    """
    if profile_type not in ('weekday_hour', 'uniform'):
        raise ValueError("profile_type must be 'weekday_hour' or 'uniform'")
    shape = verify_hourly_shape(population_shape)
    required = {'month','predicted_kwh'}
    if not required.issubset(monthly_forecasts.columns):
        raise ValueError(f'Monthly forecasts missing {sorted(required-set(monthly_forecasts.columns))}')
    monthly = monthly_forecasts.copy()
    monthly['month'] = pd.to_datetime(monthly.month)
    if monthly.month.isna().any() or monthly.month.dt.day.ne(1).any():
        raise ValueError('Forecast month must be first day of a calendar month')
    if monthly.month.duplicated().any() or monthly.month.empty:
        raise ValueError('Forecast months must be nonempty and unique')
    monthly = monthly.sort_values('month').reset_index(drop=True)
    expected_months = pd.date_range(monthly.month.iloc[0],periods=len(monthly),freq='MS')
    if not np.array_equal(monthly.month.to_numpy(),expected_months.to_numpy()):
        raise ValueError('Monthly forecasts must have consecutive calendar months')
    monthly['predicted_kwh'] = pd.to_numeric(monthly.predicted_kwh,errors='raise')
    if not np.isfinite(monthly.predicted_kwh.to_numpy(float)).all() or monthly.predicted_kwh.lt(0).any():
        raise ValueError('Monthly kWh must be finite and nonnegative')
    parts=[]
    for row in monthly.itertuples(index=False):
        month = row.month
        hours = pd.date_range(month,month+pd.offsets.MonthBegin(1),freq='h',inclusive='left')
        df = pd.DataFrame({'time_local':hours})
        df['weekday'] = df.time_local.dt.dayofweek
        df['hour'] = df.time_local.dt.hour
        df = df.merge(shape,on=['weekday','hour'],how='left',validate='many_to_one',sort=False)
        if df.weight.isna().any():
            raise ValueError(f'Population hourly shape is missing dates in month {month}')
        if profile_type=='uniform':
            df['weight'] = 1.0
        total_weight = float(df.weight.sum())
        if total_weight<=0:
            raise ValueError('Profile weights sum to zero in calendar month')
        df['hour_fraction'] = df.weight/total_weight
        df['estimated_demand_kWh'] = df.hour_fraction * float(row.predicted_kwh)
        df['month'] = month
        df['profile_type'] = profile_type
        parts.append(df[['time_local','month','weekday','hour','hour_fraction','estimated_demand_kWh','profile_type']])
    result = pd.concat(parts, ignore_index=True)
    check = result.groupby('month',as_index=False).estimated_demand_kWh.sum()
    comparison = monthly[['month','predicted_kwh']].merge(check,on='month',validate='one_to_one')
    if not np.allclose(comparison.predicted_kwh,comparison.estimated_demand_kWh,atol=1e-8,rtol=1e-12):
        raise AssertionError('Monthly forecast is not conserved during hourly allocation')
    if result.time_local.duplicated().any() or result.estimated_demand_kWh.lt(0).any():
        raise AssertionError('Duplicate or negative estimated hourly demand')
    expected = sum(int(m.days_in_month)*24 for m in monthly.month)
    if len(result)!=expected:
        raise AssertionError(f'Expected {expected} hours, found {len(result)}')
    return result


def validate_monthly_hourly(monthly:pd.DataFrame, hourly:pd.DataFrame) -> pd.DataFrame:
    """Reusable zero-loss energy and month-coverage QA for 11C/12A."""
    comparison = (monthly[['month','lead_month','predicted_kwh','raw_model_kwh','history_months']]
        .merge(hourly.groupby('month',as_index=False).agg(
            estimated_hourly_total_kWh=('estimated_demand_kWh','sum'),
            hourly_records=('time_local','size'),
            hourly_min_kWh=('estimated_demand_kWh','min')),
            on='month',validate='one_to_one'))
    comparison['expected_hours'] = comparison.month.dt.days_in_month*24
    comparison['difference_kWh'] = comparison.estimated_hourly_total_kWh-comparison.predicted_kwh
    comparison['pass'] = (comparison.difference_kWh.abs()<1e-8) & (
        comparison.hourly_records==comparison.expected_hours) & (comparison.hourly_min_kWh>=0)
    if not comparison['pass'].all():
        raise AssertionError('Household hourly energy conservation / hour coverage failed')
    return comparison


def forecast_and_estimate(root: str | Path, monthly_history_kwh,
                          last_bill_month:str, *, population_shape:pd.DataFrame|None=None,
                          profile_type:str='weekday_hour',
                          household_models:dict|None=None) -> dict[str,Any]:
    """Single dashboard-ready entrypoint: bill history -> monthly -> hourly.

    Caller can cache the shape and models once in Streamlit; no source Parquet
    access, no model training, and no downloaded household information needed.
    """
    root = Path(root)
    if household_models is None:
        household_models,_=load_household_models(root)
    if population_shape is None:
        population_shape,_=load_or_build_population_shape(root)
    monthly = predict_household(monthly_history_kwh,last_bill_month,household_models)
    hourly = estimate_hourly_demand(monthly,population_shape,profile_type=profile_type)
    qa = validate_monthly_hourly(monthly,hourly)
    return {
        'monthly':monthly,
        'hourly':hourly,
        'qa':qa,
        'forecast_12_month_total_kWh':float(monthly.predicted_kwh.sum()),
        'forecast_start':monthly.month.min(),
        'forecast_end_month':monthly.month.max(),
        'history_months':len(monthly_history_kwh),
        'profile_type':profile_type,
    }


def save_integration_outputs(output_dir:str|Path, result:dict[str,Any], *,
                             prefix:str='household') -> dict[str,Path]:
    """Write dashboard-facing numeric outputs; don't persist customer bills."""
    out=Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    paths={
        'monthly':out/f'{prefix}_monthly.csv',
        'hourly':out/f'{prefix}_hourly.csv',
        'qa':out/f'{prefix}_qa.csv',
        'summary':out/f'{prefix}_summary.json',
    }
    result['monthly'].to_csv(paths['monthly'],index=False)
    result['hourly'].to_csv(paths['hourly'],index=False)
    result['qa'].to_csv(paths['qa'],index=False)
    summary={
        'historical_input_months':int(result['history_months']),
        'forecast_start_month':str(result['forecast_start'].date()),
        'forecast_end_month':str(result['forecast_end_month'].date()),
        'forecast_horizon_months':12,
        'forecast_12_month_total_kWh':float(result['forecast_12_month_total_kWh']),
        'estimated_hourly_records':int(len(result['hourly'])),
        'profile_type':str(result['profile_type']),
        'monthly_hourly_energy_conservation_passed':bool(result['qa']['pass'].all()),
        'interpretation':'monthly kWh = ML forecast; hourly kWh = profile-based estimate, not independently ML-predicted',
    }
    paths['summary'].write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return paths
