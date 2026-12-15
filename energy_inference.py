"""FYP inference helpers for the selected Solar RF–ET and Household models.

Input data for solar must already have the 11 engineered features in the frozen
training format. This module does NOT fetch weather forecasts or claim a
12-month future-weather forecast.

Household bill values are chronological (oldest to newest) and represent
consecutive complete calendar months. Outputs are monthly ML predictions;
any eventual hourly load is an *estimated profile*, not a direct ML forecast.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import joblib

SOLAR_FEATURES = [
    'shortwave_radiation', 'global_tilted_irradiance', 'temperature_2m',
    'cloud_cover', 'wind_speed_10m', 'latitude', 'longitude',
    'hour_sin', 'hour_cos', 'doy_sin', 'doy_cos'
]
SOLAR_MAX_W_PER_KWP = 1200.0
SOLAR_ET_WEIGHT = 0.25
HOUSEHOLD_FEATURE_SUFFIX = ['month_sin', 'month_cos', 'days_in_month']
HOUSEHOLD_MODELS = {1: 'HistGB', 6: 'ExtraTrees', 12: 'ExtraTrees'}
HOUSEHOLD_ANCHOR = {1: 0.0, 6: 0.8, 12: 0.0}


def _load_manifest(p):
    file = Path(p)
    if not file.is_file():
        raise FileNotFoundError(f'Missing model manifest: {file}')
    return json.loads(file.read_text(encoding='utf-8'))


def load_solar_models(fyp_root):
    """Read the V2 solar model manifest; do not use the 50-tree paper baseline."""
    root = Path(fyp_root)
    meta = _load_manifest(root / 'outputs/final_model_bundle/solar_model_manifest.json')
    assert meta['features'] == SOLAR_FEATURES, 'Unexpected Solar feature order'
    assert abs(float(meta['extra_trees_weight']) - SOLAR_ET_WEIGHT) < 1e-12
    paths = {name: root / rel for name, rel in meta['models'].items()}
    if not all(p.is_file() for p in paths.values()):
        raise FileNotFoundError('Solar .joblib missing. Run notebook 09 export cell first.')
    models = {name: joblib.load(p) for name, p in paths.items()}
    for name, model in models.items():
        if not hasattr(model, 'predict'):
            raise TypeError(f'{name}: not a predictive model')
        if hasattr(model, 'feature_names_in_'):
            assert list(model.feature_names_in_) == SOLAR_FEATURES
    return models, meta


def predict_solar(weather_features, pv_capacity_kwp, models):
    """Solar generation prediction for aligned hourly weather rows.

    Requires all trained weather features, including site-specific GTI oriented
    as in the training data. Returns kWh per one-hour slot; weather supplied
    from forecasts requires independent compatibility/error validation.
    """
    x = pd.DataFrame(weather_features).copy()
    missing = set(SOLAR_FEATURES) - set(x.columns)
    if missing:
        raise ValueError(f'Missing solar model features: {sorted(missing)}')
    xfeat = x[SOLAR_FEATURES].astype('float32')
    if not np.isfinite(xfeat.to_numpy()).all():
        raise ValueError('Solar features contain missing/non-finite values')
    if not np.isfinite(pv_capacity_kwp) or not 0 < pv_capacity_kwp <= 1000:
        raise ValueError('pv_capacity_kwp must be finite and within (0, 1000]')
    if set(models) != {'rf', 'et'}:
        raise ValueError('models must contain rf and et')
    rf = np.clip(np.asarray(models['rf'].predict(xfeat), float), 0, SOLAR_MAX_W_PER_KWP)
    et = np.clip(np.asarray(models['et'].predict(xfeat), float), 0, SOLAR_MAX_W_PER_KWP)
    p = (1 - SOLAR_ET_WEIGHT) * rf + SOLAR_ET_WEIGHT * et
    night = xfeat['global_tilted_irradiance'].to_numpy() <= 1.0
    p[night] = 0.0
    if not np.isfinite(p).all():
        raise ValueError('Solar prediction contains nonfinite values')
    result = pd.DataFrame({
        'predicted_W_per_kWp': p,
        'solar_generation_kWh': p * float(pv_capacity_kwp) / 1000.0,
        'pv_capacity_kwp': float(pv_capacity_kwp)
    })
    if 'time_local' in x:
        result.insert(0, 'time_local', pd.to_datetime(x['time_local']).to_numpy())
    if 'site_id' in x:
        result.insert(0, 'site_id', x['site_id'].to_numpy())
    return result


def household_feature_names(history_months):
    if history_months not in HOUSEHOLD_MODELS:
        raise ValueError('History length must be exactly 1, 6, or 12 months')
    return [f'lag{i}' for i in range(1, history_months + 1)] + HOUSEHOLD_FEATURE_SUFFIX


def load_household_models(fyp_root):
    root = Path(fyp_root)
    meta = _load_manifest(root / 'outputs/final_model_bundle/household_model_manifest.json')
    models = {}
    for h in (1, 6, 12):
        desc = meta['models'][str(h)]
        if desc['algorithm'] != HOUSEHOLD_MODELS[h] or desc['features'] != household_feature_names(h):
            raise ValueError(f'Household manifest mismatch for {h} month(s)')
        if abs(float(desc['annual_anchor_weight']) - HOUSEHOLD_ANCHOR[h]) > 1e-10:
            raise ValueError(f'Household annual anchor mismatch for {h} month(s)')
        path = root / desc['path']
        if not path.is_file():
            raise FileNotFoundError(path)
        model = joblib.load(path)
        if hasattr(model, 'feature_names_in_'):
            assert list(model.feature_names_in_) == household_feature_names(h)
        models[h] = model
    return models, meta


def _first_forecast_month(last_bill_month):
    try:
        m = pd.Period(str(last_bill_month), freq='M')
    except Exception as e:
        raise ValueError("last_bill_month must be like '2026-11'") from e
    return (m + 1).to_timestamp()


def predict_household(monthly_history_kwh, last_bill_month, models, months=12):
    """Recursive next-12-month forecast from 1/6/12 CONSECUTIVE past bills.

    `monthly_history_kwh` is oldest to most recent. Future actual consumption
    never enters the recursive lag state. 6-month annual anchoring is applied
    AFTER the 12 raw predictions, using only the original input history.
    """
    history = np.asarray(monthly_history_kwh, dtype=float).reshape(-1)
    h = len(history)
    if h not in HOUSEHOLD_MODELS:
        raise ValueError('Enter exactly 1, 6, or 12 monthly kWh values')
    if months != 12:
        raise ValueError('The selected Household model was evaluated for 12 months')
    if h not in models:
        raise KeyError(f'Missing trained Household model for {h} months')
    if not np.isfinite(history).all() or np.any(history < 0):
        raise ValueError('Monthly kWh values must be finite and non-negative')
    start = _first_forecast_month(last_bill_month)
    dates = pd.date_range(start, periods=months, freq='MS')
    state = history[::-1].copy()  # lag 1 = newest available bill
    raw_predictions = []
    for month in dates:
        features = pd.DataFrame([state], columns=[f'lag{i}' for i in range(1, h + 1)])
        features['month_sin'] = np.sin(2 * np.pi * month.month / 12)
        features['month_cos'] = np.cos(2 * np.pi * month.month / 12)
        features['days_in_month'] = month.days_in_month
        pred = float(np.asarray(models[h].predict(features[household_feature_names(h)])).reshape(-1)[0])
        if not np.isfinite(pred):
            raise ValueError('Nonfinite household prediction')
        pred = max(pred, 0.0)
        raw_predictions.append(pred)
        state = np.r_[pred, state[:-1]]
    raw = np.array(raw_predictions)
    original_mean = float(history.mean())
    anchor_weight = HOUSEHOLD_ANCHOR[h]
    if anchor_weight:
        fully_anchored = raw * (12 * original_mean / raw.sum()) if raw.sum() > 0 else np.full(12, original_mean)
        out = (1 - anchor_weight) * raw + anchor_weight * fully_anchored
    else:
        out = raw.copy()
    assert np.isfinite(out).all() and (out >= 0).all()
    return pd.DataFrame({
        'month': dates,
        'lead_month': np.arange(1, months+1),
        'predicted_kwh': out,
        'raw_model_kwh': raw,
        'historical_mean_kwh': original_mean,
        'history_months': h,
        'algorithm': HOUSEHOLD_MODELS[h],
        'annual_anchor_weight': anchor_weight
    })
