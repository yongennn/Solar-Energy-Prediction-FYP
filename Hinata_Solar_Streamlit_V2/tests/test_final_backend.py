"""Fast deterministic tests; fake estimators never fit or touch model files."""
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import sys,unittest
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import engine as e
ORIGINAL_ASSESS=e.assess

class MonthlyModel:
    def predict(self,frame):
        # Predict from available lags only, then let the real frozen inference
        # helper apply its recursion, calendar features and six-month anchor.
        return frame.filter(regex=r'^lag\d').mean(axis=1).to_numpy()*1.01

class SolarModel:
    def __init__(self,value): self.value=value
    def predict(self,frame): return np.full(len(frame),self.value)

def fixture_settings(count=12):
    return e.Settings('kuala_lumpur',4.,tuple((str(p),300.+i*15) for i,p in enumerate(pd.period_range(end='2026-10',periods=count,freq='M'))),'2026-10')

def fixtures():
    shape=pd.DataFrame([{'weekday':d,'hour':h,'weight':1+(h>=18)} for d in range(7) for h in range(24)])
    t=pd.date_range('2023-01-01','2024-01-01',freq='h',inclusive='left')
    ref=pd.DataFrame({'time_local':t,'solar_generation_kWh':np.maximum(0,np.sin((t.hour-6)*np.pi/12))*.6,'pv_capacity_kwp':1.,'site_id':'kuala_lumpur'})
    meta={'models':{str(n):{'algorithm':'HistGB' if n==1 else 'ExtraTrees','annual_anchor_weight':.8 if n==6 else 0.} for n in [1,6,12]}}
    models={n:MonthlyModel() for n in [1,6,12]}
    return shape,ref,({},models,{},meta)

def mocked_assessment(s):
    shape,ref,resources=fixtures()
    with patch.object(e,'source_revision',return_value=('test-source',)),patch.object(e,'model_resources',return_value=resources),patch.object(e,'solar_reference',return_value=(ref,{'source':'TEST FIXTURE ONLY'})),patch.object(e.pd,'read_csv',return_value=shape):
        return ORIGINAL_ASSESS(s)

class FinalBackendTests(unittest.TestCase):
    def test_all_history_modes_and_cross_year(self):
        for n in (1,6,12):
            s=fixture_settings(n)
            h,m,a=mocked_assessment(s)
            self.assertEqual(len(m),12)
            self.assertEqual(str(m.month.iloc[0].date()),'2026-11-01')
            self.assertEqual(str(m.month.iloc[-1].date()),'2027-10-01')
            self.assertTrue(np.allclose(m.demand_kwh,a['monthly_prediction'].predicted_kwh))
            self.assertTrue(np.allclose(h.demand_kwh,h.self_consumed_kwh+h.grid_import_kwh))
            self.assertTrue(np.allclose(h.solar_kwh,h.self_consumed_kwh+h.surplus_kwh))
            if n==6: self.assertEqual(a['annual_anchor_weight'],.8)
    def test_invalid_bills(self):
        base=fixture_settings()
        cases=[replace(base,bills=base.bills[:3]),replace(base,bills=base.bills[::-1]),replace(base,bills=base.bills[:-1]+(base.bills[0],)),replace(base,bills=((base.bills[0][0],float('nan')),)+base.bills[1:]),replace(base,bills=((base.bills[0][0],0.),)+base.bills[1:]),replace(base,last_bill_month='2099-12',bills=(('2099-12',500.),))]
        for s in cases:
            with self.assertRaises(ValueError):e.validate_settings(s)
    def test_patterns_capacity_zero_and_scenarios(self):
        s=fixture_settings()
        h,m,a=mocked_assessment(s)
        h2,m2,a2=mocked_assessment(replace(s,capacity_kwp=8.))
        self.assertAlmostEqual(a2['solar_kwh'],2*a['solar_kwh'])
        self.assertLess(a2['grid_import_kwh'],a['grid_import_kwh'])
        _,_,zero=mocked_assessment(replace(s,capacity_kwp=0.))
        self.assertAlmostEqual(zero['solar_kwh'],0.)
        self.assertAlmostEqual(zero['annual_bill_savings_rm'],0.)
        self.assertAlmostEqual(zero['grid_dependency_pct'],100.)
        row=a['capacity_scenarios'].query('`Capacity kWp` == 4').iloc[0]
        self.assertAlmostEqual(row['Annual bill savings RM'],a['annual_bill_savings_rm'])
        for pattern in ('daytime_tilt','evening_tilt'):
            hx,mx,ax=mocked_assessment(replace(s,pattern=pattern))
            self.assertTrue(np.allclose(mx.demand_kwh,m.demand_kwh))
            self.assertFalse(np.allclose(hx.demand_kwh,h.demand_kwh))
        self.assertEqual(len(a['consumption_scenarios']),4)
    def test_tariff_reconciliation_and_dates(self):
        _,m,a=mocked_assessment(fixture_settings())
        self.assertAlmostEqual(a['annual_bill_savings_rm'],float((m.without_bill_rm-m.with_bill_rm).sum()))
        self.assertEqual(e.analysis.protected_limit_kwh(pd.Timestamp('2026-11-01')),800.)
        self.assertEqual(e.analysis.protected_limit_kwh(pd.Timestamp('2027-01-01')),600.)
        unsupported=replace(fixture_settings(1),last_bill_month='2024-05',bills=(('2024-05',500.),))
        h,m,a=mocked_assessment(unsupported)
        self.assertFalse(a['financial_available'])
        self.assertIsNone(a['annual_bill_savings_rm'])
        self.assertTrue(m.with_bill_rm.isna().all())
        self.assertGreater(a['solar_kwh'],0)
        csv=m.to_csv(index=False)
        self.assertIn('2024-06-01',csv)
    def test_leap_day_blocks(self):
        s=replace(fixture_settings(1),last_bill_month='2024-01',bills=(('2024-01',500.),))
        with self.assertRaisesRegex(ValueError,'Feb29'):mocked_assessment(s)
    def test_positive_capacity_cannot_hide_zero_solar_source(self):
        shape,ref,resources=fixtures()
        ref['solar_generation_kWh']=0.
        with patch.object(e,'source_revision',return_value=('test-source',)),patch.object(e,'model_resources',return_value=resources),patch.object(e,'solar_reference',return_value=(ref,{})),patch.object(e.pd,'read_csv',return_value=shape):
            with self.assertRaisesRegex(ValueError,'no valid positive generation'):
                ORIGINAL_ASSESS(fixture_settings())
    def test_city_provenance_and_missing_models(self):
        self.assertEqual(len(e.locations()),8)
        with self.assertRaises(ValueError):e.validate_provenance({'mode':'forecast'},'kuala_lumpur','historical')
        meta={'mode':'historical','site_id':'kuala_lumpur','frozen_model_changed':False,'gtI_azimuth_training_degrees':180,'target_is_pvgis_simulated':True,'api':{'request_url':e.weather.API_URLS['historical'],'params':e.weather._params('historical','kuala_lumpur','2023-01-01','2023-12-31',7)}}
        meta['api']['api_hourly_units']=dict(e.weather.EXPECTED_UNITS)
        e.validate_provenance(meta,'kuala_lumpur','historical')
        with self.assertRaises(ValueError):e.validate_provenance(meta,'ipoh','historical')
        meta['api']['params']['azimuth']=0
        with self.assertRaises(ValueError):e.validate_provenance(meta,'kuala_lumpur','historical')
        with self.assertRaises(FileNotFoundError):e.model_revision(Path(__file__).parent/'nonexistent-root')
    def test_failed_forecast_and_staleness(self):
        with patch.object(e,'model_resources',return_value=fixtures()[2]),patch.object(e.weather,'fetch_weather',side_effect=RuntimeError('API outage')):
            with self.assertRaisesRegex(RuntimeError,'API outage'):e.short_term('kuala_lumpur',4.)
        with patch.object(e,'model_resources',return_value=fixtures()[2]),patch.object(e.weather,'fetch_weather',return_value=(pd.DataFrame(),{'request_url':e.weather.API_URLS['forecast'],'params':e.weather._params('forecast','kuala_lumpur',None,None,7),'retrieved_at_utc':'2000-01-01T00:00:00+00:00'})):
            with self.assertRaisesRegex(ValueError,'stale'):e.short_term('kuala_lumpur',4.)
    def test_partial_forecast_missing_gti_and_weather_model_change(self):
        clock=pd.Timestamp.now(tz='Asia/Kuala_Lumpur').tz_localize(None).ceil('h')
        times=pd.date_range(clock,periods=3,freq='h')
        payload={'timezone':e.weather.TIMEZONE,'hourly_units':dict(e.weather.EXPECTED_UNITS),'hourly':{
            'time':[str(t) for t in times],'shortwave_radiation':[0.,400.,300.],
            'global_tilted_irradiance':[0.,400.,300.],'temperature_2m':[25.]*3,
            'cloud_cover':[20.]*3,'wind_speed_10m':[2.]*3}}
        raw=e.weather.normalise_hourly(payload,'kuala_lumpur','forecast',None,None)
        self.assertEqual(len(raw),3)
        meta={'request_url':e.weather.API_URLS['forecast'],'params':e.weather._params('forecast','kuala_lumpur',None,None,7),'retrieved_at_utc':pd.Timestamp.now(tz='UTC').isoformat()}
        resources=({'rf':SolarModel(500.),'et':SolarModel(600.)},{},{},{})
        with patch.object(e,'model_resources',return_value=resources),patch.object(e.weather,'fetch_weather',return_value=(raw,meta)):
            forecast,_=e.short_term('kuala_lumpur',2.)
            self.assertEqual(len(forecast),3)
            self.assertEqual(forecast.solar_generation_kWh.iloc[0],0.)
            self.assertAlmostEqual(forecast.solar_generation_kWh.iloc[1],1.05)
            meta['params']['models']='era5'
            with self.assertRaisesRegex(ValueError,'contract'):e.short_term('kuala_lumpur',2.)
        del payload['hourly']['global_tilted_irradiance']
        with self.assertRaisesRegex(ValueError,'missing'):e.weather.normalise_hourly(payload,'kuala_lumpur','forecast',None,None)

if __name__=='__main__':unittest.main(verbosity=2)
