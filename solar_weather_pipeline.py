"""Reusable Open-Meteo -> frozen Solar RF/ET prediction pipeline.

Historical mode: ERA5 reanalysis. Describes historical-weather-based
solar scenarios; it is NOT a future-year weather forecast.
Forecast mode: Open-Meteo best-match forecast weather; 1-7 calendar days,
subject to forecast horizon and differing weather-model input distributions.

The *frozen* 2005-2022 V3 training collector requested GTI at tilt=10,
Open-Meteo azimuth=180 (NORTH according to Open-Meteo docs). The column
'gti_south_wm2' is historically misleading. Retain original settings for
model-input reproducibility; do not silently change panel orientation.
"""

from __future__ import annotations

import calendar
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests

from energy_inference import SOLAR_FEATURES, predict_solar

TIMEZONE = "Asia/Kuala_Lumpur"
TILT_DEGREES = 10.0
AZIMUTH_DEGREES = 180.0  # Open-Meteo definition: ±180 = NORTH
HISTORICAL_MODEL = "era5"
API_URLS = {
    "historical": "https://archive-api.open-meteo.com/v1/archive",
    "forecast": "https://api.open-meteo.com/v1/forecast",
}
WEATHER_VARIABLES = [
    "shortwave_radiation", "global_tilted_irradiance", "temperature_2m",
    "cloud_cover", "wind_speed_10m"
]
EXPECTED_UNITS = {
    "shortwave_radiation": "W/m²",
    "global_tilted_irradiance": "W/m²",
    "temperature_2m": "°C",
    "cloud_cover": "%",
    "wind_speed_10m": "m/s",
}
SOURCE_COLS = {
    "shortwave_radiation_v3": "shortwave_radiation",
    "gti_south_wm2": "global_tilted_irradiance",
    "temperature_2m_v3": "temperature_2m",
    "cloud_cover_v3": "cloud_cover",
    "wind_speed_10m_v3": "wind_speed_10m",
    "hour_sin": "hour_sin", "hour_cos": "hour_cos",
    "doy_sin": "doy_sin", "doy_cos": "doy_cos",
}
SITES = {
    "kuala_lumpur": {"name": "Kuala Lumpur", "lat": 3.1390, "lon": 101.6869, "training": "seen"},
    "george_town": {"name": "George Town", "lat": 5.4141, "lon": 100.3288, "training": "seen"},
    "johor_bahru": {"name": "Johor Bahru", "lat": 1.4927, "lon": 103.7414, "training": "seen"},
    "ipoh": {"name": "Ipoh", "lat": 4.5975, "lon": 101.0901, "training": "seen"},
    "melaka": {"name": "Melaka", "lat": 2.1896, "lon": 102.2501, "training": "seen"},
    "alor_setar": {"name": "Alor Setar", "lat": 6.1248, "lon": 100.3678, "training": "seen"},
    "kuantan": {"name": "Kuantan", "lat": 3.8077, "lon": 103.3260, "training": "unseen_site_evaluation"},
    "kota_bharu": {"name": "Kota Bharu", "lat": 6.1254, "lon": 102.2381, "training": "unseen_site_evaluation"},
}


def find_project_root(start: str | Path | None = None, override: str | Path | None = None) -> Path:
    """Find FYP root; requires exported solar manifest AND inference helper."""
    if override is not None:
        candidates = [Path(override).expanduser()]
    else:
        current = Path(start or Path.cwd()).resolve()
        candidates = [current, *current.parents, current / "FYP", current.parent / "FYP"]
    for base in candidates:
        if (base / "outputs/final_model_bundle/solar_model_manifest.json").is_file():
            return base.resolve()
    raise FileNotFoundError("FYP root not found (needs outputs/final_model_bundle/solar_model_manifest.json). Set FYP_ROOT_OVERRIDE.")


def _params(mode: str, site_id: str, start_date: str | None, end_date: str | None,
            forecast_days: int) -> dict:
    if mode not in API_URLS:
        raise ValueError("mode must be 'historical' or 'forecast'")
    if site_id not in SITES:
        raise ValueError(f"Unknown site_id. Choose from {list(SITES)}")
    site = SITES[site_id]
    p = {
        "latitude": site["lat"], "longitude": site["lon"],
        "timezone": TIMEZONE,
        "hourly": ",".join(WEATHER_VARIABLES),
        "tilt": TILT_DEGREES, "azimuth": AZIMUTH_DEGREES,
        "wind_speed_unit": "ms", "temperature_unit": "celsius",
    }
    if mode == "historical":
        if not start_date or not end_date:
            raise ValueError("historical mode requires start_date and end_date (YYYY-MM-DD)")
        start, end = pd.Timestamp(start_date), pd.Timestamp(end_date)
        if start > end or start.time() != pd.Timestamp(start.date()).time() or end.time() != pd.Timestamp(end.date()).time():
            raise ValueError("Use ordered calendar dates YYYY-MM-DD")
        p.update({"start_date": start.strftime("%Y-%m-%d"),
                  "end_date": end.strftime("%Y-%m-%d"), "models": HISTORICAL_MODEL})
    else:
        if not isinstance(forecast_days, int) or not 1 <= forecast_days <= 7:
            raise ValueError("forecast_days must be an integer from 1 to 7")
        p["forecast_days"] = forecast_days
        # Do not set 'models=era5': ERA5 is reanalysis, not a future forecasting model.
    return p


def _read_api(url: str, params: dict, cache_dir: Path, mode: str,
              forecast_cache_minutes: int = 30, force_refresh: bool = False) -> tuple[dict, dict]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256(json.dumps({"url": url, "params": params},
                                             sort_keys=True).encode()).hexdigest()[:20]
    cache_path = cache_dir / f"openmeteo_{mode}_{fingerprint}.json"
    now = datetime.now(timezone.utc)
    if cache_path.is_file() and not force_refresh:
        stored = json.loads(cache_path.read_text(encoding="utf-8"))
        timestamp = datetime.fromisoformat(stored["retrieved_at_utc"])
        age_minutes = (now - timestamp).total_seconds() / 60
        if mode == "historical" or (0 <= age_minutes <= forecast_cache_minutes):
            return stored["payload"], {
                "request_url": url, "params": params, "retrieved_at_utc": stored["retrieved_at_utc"],
                "retrieval_type": "disk_cache", "cache_path": str(cache_path),
                "mode": mode,
            }

    try:
        response = requests.get(url, params=params, timeout=120)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Open-Meteo {mode} API request failed; check connection/request: {exc}") from exc
    except ValueError as exc:
        raise RuntimeError("Open-Meteo responded with invalid JSON") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise RuntimeError(f"Open-Meteo returned an API error: {payload.get('reason', payload)}")
    if "hourly" not in payload:
        raise RuntimeError("Open-Meteo API response has no hourly block")
    stored = {"retrieved_at_utc": now.isoformat(), "payload": payload,
              "request_url": url, "params": params}
    tmp = cache_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
    tmp.replace(cache_path)
    return payload, {
        "request_url": url, "params": params, "retrieved_at_utc": now.isoformat(),
        "retrieval_type": "fresh_api", "cache_path": str(cache_path), "mode": mode,
    }


def normalise_hourly(payload: dict, site_id: str, mode: str, start_date: str | None,
                     end_date: str | None) -> pd.DataFrame:
    """Preserve API's local-clock times. Do NOT convert Asia/Kuala_Lumpur time to UTC."""
    if payload.get("timezone") != TIMEZONE:
        raise ValueError(f"Open-Meteo returned timezone={payload.get('timezone')} instead of {TIMEZONE}")
    hourly = payload["hourly"]
    fields = ["time", *WEATHER_VARIABLES]
    missing = set(fields) - set(hourly)
    if missing:
        raise ValueError(f"Open-Meteo missing variables: {sorted(missing)}")
    if len({len(hourly[col]) for col in fields}) != 1:
        raise ValueError("Open-Meteo hourly column arrays have different lengths")
    observed_units = payload.get("hourly_units", {})
    wrong_units = {field: (observed_units.get(field), unit)
                   for field, unit in EXPECTED_UNITS.items()
                   if observed_units.get(field) != unit}
    if wrong_units:
        raise ValueError(f"Open-Meteo unit mismatch: {wrong_units}")
    df = pd.DataFrame({field: hourly[field] for field in fields})
    parsed = pd.to_datetime(df.pop("time"), errors="raise")
    if parsed.dt.tz is not None:
        parsed = parsed.dt.tz_convert(TIMEZONE).dt.tz_localize(None)
    df.insert(0, "time_local", parsed)
    df.insert(0, "site_id", site_id)
    df["latitude"] = SITES[site_id]["lat"]
    df["longitude"] = SITES[site_id]["lon"]
    df = df.sort_values("time_local").reset_index(drop=True)
    if df.empty or df.time_local.duplicated().any():
        raise ValueError("Weather timestamps are empty or duplicated")
    if not df.time_local.diff().dropna().eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Hourly weather contains gaps or non-hour intervals")
    for field in WEATHER_VARIABLES:
        df[field] = pd.to_numeric(df[field], errors="coerce")
    if not np.isfinite(df[WEATHER_VARIABLES].to_numpy(dtype=float)).all():
        raise ValueError("Missing or non-finite weather values: no hidden imputation")
    if (df[["shortwave_radiation", "global_tilted_irradiance", "wind_speed_10m"]] < 0).any().any():
        raise ValueError("Negative solar radiation or wind speed")
    if not df.cloud_cover.between(0, 100).all():
        raise ValueError("Invalid cloud-cover percentage")
    if mode == "historical":
        expected = pd.date_range(start=start_date,
                                 end=pd.Timestamp(end_date) + pd.Timedelta(hours=23), freq="h")
        if len(df) != len(expected) or not df.time_local.equals(pd.Series(expected, name="time_local")):
            raise ValueError(f"Historical API times do not match complete local date range: expected {len(expected)}, received {len(df)}")
    elif mode == "forecast":
        # An hourly value is the MEAN OVER THE PRECEDING HOUR, and 10C should
        # never include a period ending before the query time.
        now_local = pd.Timestamp(datetime.now(ZoneInfo(TIMEZONE))).tz_localize(None)
        next_hour_end = now_local.ceil("h")
        df = df.loc[df.time_local >= next_hour_end].reset_index(drop=True)
        if df.empty:
            raise ValueError("Forecast API returned no future-hour observations")
    return df


def fetch_weather(site_id: str, mode: str, cache_dir: str | Path,
                  start_date: str | None = None, end_date: str | None = None,
                  forecast_days: int = 7, force_refresh: bool = False) -> tuple[pd.DataFrame, dict]:
    p = _params(mode, site_id, start_date, end_date, forecast_days)
    url = API_URLS[mode]
    payload, provenance = _read_api(url, p, Path(cache_dir), mode,
                                   force_refresh=force_refresh)
    weather = normalise_hourly(payload, site_id, mode, start_date, end_date)
    provenance["returned_hourly_rows"] = len(weather)
    provenance["time_start_local"] = str(weather.time_local.iloc[0])
    provenance["time_end_local"] = str(weather.time_local.iloc[-1])
    provenance["api_hourly_units"] = payload.get("hourly_units", {})
    provenance["site_training_class"] = SITES[site_id]["training"]
    provenance["gtI_orientation_note"] = "azimuth=180 is north in Open-Meteo's documented GTI convention; matches frozen training source"
    if mode == "forecast":
        provenance["weather_model_note"] = "Open-Meteo forecast best-match models, not historical ERA5; forecast performance not yet independently evaluated"
    return weather, provenance


def engineer_solar_features(weather: pd.DataFrame) -> pd.DataFrame:
    """Exact V3 cyclic features: local-clock hour /24; day-of-year /365.25."""
    features = weather.copy()
    t = pd.to_datetime(features.time_local)
    h_angle = 2 * np.pi * t.dt.hour.to_numpy(dtype=float) / 24.0
    doy_angle = 2 * np.pi * t.dt.dayofyear.to_numpy(dtype=float) / 365.25
    features["hour_sin"] = np.sin(h_angle)
    features["hour_cos"] = np.cos(h_angle)
    features["doy_sin"] = np.sin(doy_angle)
    features["doy_cos"] = np.cos(doy_angle)
    if not np.isfinite(features[SOLAR_FEATURES].to_numpy(dtype=np.float32)).all():
        raise ValueError("Solar engineered features include non-finite values")
    assert list(features[SOLAR_FEATURES].columns) == SOLAR_FEATURES
    return features


def compare_against_v3(features: pd.DataFrame, root: str | Path) -> tuple[pd.DataFrame, dict]:
    """Compare 5 API weather + 4 cyclic inputs against V3 for overlap only."""
    path = Path(root) / "outputs/malaysia_solar_fullhistory_v3/aligned_fullhistory_weather_and_pvgis_reference.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"Original Solar V3 source missing: {path}")
    # Read a single location's columns. Pandas correctly preserves local timezone.
    src = pd.read_parquet(path, columns=["site_id", "time_local", *SOURCE_COLS.keys()],
                          filters=[("site_id", "=", str(features.site_id.iloc[0]))])
    src["time_local"] = pd.to_datetime(src.time_local)
    if src.time_local.dt.tz is not None:
        src["time_local"] = src.time_local.dt.tz_localize(None)
    src = src.rename(columns=SOURCE_COLS)
    src = src.loc[src.time_local.between(features.time_local.min(), features.time_local.max())]
    if src.duplicated(["site_id", "time_local"]).any():
        raise ValueError("Duplicate original V3 site/time keys")
    match = features[["site_id", "time_local", *SOURCE_COLS.values()]].merge(
        src, on=["site_id", "time_local"], how="left", validate="one_to_one",
        indicator=True, suffixes=("_api", "_v3"))
    good = match.loc[match._merge.eq("both")]
    rows = []
    for field in SOURCE_COLS.values():
        if good.empty:
            rows.append({"feature": field, "matched_hours": 0, "mean_absolute_difference": None,
                         "maximum_absolute_difference": None})
            continue
        diff = (good[f"{field}_api"].to_numpy(dtype=float) -
                good[f"{field}_v3"].to_numpy(dtype=float))
        if not np.isfinite(diff).all():
            raise ValueError(f"Original V3 has missing values for matching feature: {field}")
        rows.append({"feature": field, "matched_hours": len(good),
                     "mean_absolute_difference": float(np.abs(diff).mean()),
                     "maximum_absolute_difference": float(np.abs(diff).max())})
    overlap = len(good) / len(features)
    report = {"total_hours": len(features), "matched_hours": len(good),
              "coverage_ratio": overlap, "source_available": bool(len(good)),
              "all_features_max_abs_difference": max(
                  (r["maximum_absolute_difference"] or 0 for r in rows), default=0),
              "note": "No source overlap means no archive comparison is available; do not claim feature matching" if not len(good) else "Comparisons are restricted to matching local hours",
              }
    return pd.DataFrame(rows), report


def _full_period_hours(kind: str, key: pd.Timestamp) -> int:
    if kind == "day":
        return 24
    if kind == "month":
        return calendar.monthrange(key.year, key.month)[1] * 24
    if kind == "year":
        return (366 if calendar.isleap(key.year) else 365) * 24
    raise ValueError(kind)


def aggregate_energy(hourly: pd.DataFrame, freq: str) -> pd.DataFrame:
    """No extrapolation from partial periods; report observed vs expected hours."""
    if freq not in ("D", "MS", "YS"):
        raise ValueError("freq must be D, MS, or YS")
    kind = {"D": "day", "MS": "month", "YS": "year"}[freq]
    records = hourly.assign(period_start=pd.to_datetime(hourly.time_local).dt.to_period(
        {"D": "D", "MS": "M", "YS": "Y"}[freq]).dt.start_time)
    out = records.groupby("period_start", as_index=False).agg(
        site_id=("site_id", "first"),
        observed_hours=("solar_generation_kWh", "size"),
        solar_generation_kWh=("solar_generation_kWh", "sum"),
        pv_capacity_kwp=("pv_capacity_kwp", "first"))
    out["expected_hours"] = out.period_start.map(lambda x: _full_period_hours(kind, x)).astype(int)
    out["coverage_ratio"] = out.observed_hours / out.expected_hours
    out["complete_period"] = out.observed_hours.eq(out.expected_hours)
    return out


def predict_solar_energy(features: pd.DataFrame, capacity_kwp: float,
                         models: dict) -> dict[str, pd.DataFrame]:
    """Use frozen 09 models, then aggregate hour energy, not instantaneous power."""
    predictions = predict_solar(features, pv_capacity_kwp=capacity_kwp, models=models)
    # Make output order and timestamps deterministic.
    hourly = predictions.sort_values("time_local").reset_index(drop=True)
    if hourly.duplicated(["site_id", "time_local"]).any():
        raise ValueError("Duplicate prediction hours")
    if not hourly.time_local.diff().dropna().eq(pd.Timedelta(hours=1)).all():
        raise ValueError("Prediction timestamps are not hourly-continuous")
    results = {"hourly": hourly}
    for name, freq in (("daily", "D"), ("monthly", "MS"), ("annual", "YS")):
        results[name] = aggregate_energy(hourly, freq)
        delta = abs(float(results[name].solar_generation_kWh.sum()) - float(hourly.solar_generation_kWh.sum()))
        if delta > 1e-7 * max(1, float(hourly.solar_generation_kWh.sum())):
            raise AssertionError(f"Energy total mismatch in {name} aggregation")
    night = features.sort_values("time_local").reset_index(drop=True).global_tilted_irradiance.le(1)
    if not hourly.loc[night.to_numpy(), "solar_generation_kWh"].eq(0).all():
        raise AssertionError("Frozen model nighttime-output postprocess failed")
    return results


def save_outputs(out_dir: str | Path, mode: str, site_id: str, results: dict,
                 provenance: dict, feature_audit: pd.DataFrame | None = None,
                 audit_report: dict | None = None) -> dict[str, str]:
    """Stable paths per mode/location; preserve traceable API provenance."""
    root = Path(out_dir) / mode / site_id
    root.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, df in results.items():
        target = root / f"{mode}_{site_id}_{name}.csv"
        df.to_csv(target, index=False)
        paths[name] = str(target)
    if feature_audit is not None:
        target = root / f"{mode}_{site_id}_v3_feature_audit.csv"
        feature_audit.to_csv(target, index=False)
        paths["feature_audit"] = str(target)
    report = {"stage": "10ABC", "mode": mode, "site_id": site_id,
              "run_at_utc": datetime.now(timezone.utc).isoformat(),
              "api": provenance, "source_comparison": audit_report,
              "frozen_model_changed": False,
              "target_is_pvgis_simulated": True,
              "gtI_azimuth_training_degrees": AZIMUTH_DEGREES,
              "gtI_azimuth_training_direction": "north",
              "results_are": ("historical reanalysis-driven energy estimates"
                              if mode == "historical" else
                              "near-term forecast-weather-driven estimates, not yet backtested"),
              "outputs": paths}
    target = root / f"{mode}_{site_id}_run_manifest.json"
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    paths["run_manifest"] = str(target)
    return paths
