"""Independent small arithmetic cases; no model fitting or network."""
from pathlib import Path
from dataclasses import replace
import sys
import unittest
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import engine as e
from backend import billing as b


def settings(**kwargs):
    return replace(e.Settings('kuala_lumpur',4.,(('2025-12',500.),),'2025-12'),**kwargs)


def month():
    t=pd.date_range('2026-01-01','2026-02-01',inclusive='left',freq='h')
    sun=np.asarray(t.hour<12)
    h=pd.DataFrame({'time_local':t,'month':t.to_period('M').to_timestamp(),
                    'demand_kWh':1.,'solar_kWh':sun*2.,'solar_self_used_kWh':sun*1.,
                    'grid_import_kWh':(~sun)*1.,'unused_solar_kWh':sun*1.,
                    'without_solar_grid_kWh':1.})
    return h,e.analysis.aggregate_energy_balance(h)


class BillingTests(unittest.TestCase):
    def test_peak_boundaries_weekends_and_named_holiday(self):
        t=pd.to_datetime(['2026-01-02 13:00','2026-01-02 14:00','2026-01-02 21:00',
                          '2026-01-02 22:00','2026-01-03 15:00','2026-01-04 15:00',
                          '2026-01-01 15:00','2026-02-17 15:00','2026-02-18 15:00'])
        self.assertEqual(b.peak_mask(t,'Domestic ToU').tolist(),[False,True,True,False,False,False,False,False,False])
        self.assertFalse(b.peak_mask(t,'Domestic General').any())
        with self.assertRaisesRegex(ValueError,'calendar unavailable'):
            b.peak_mask(pd.to_datetime(['2028-01-01']),'Domestic ToU')

    def test_hand_tou_rates_all_units_band_and_fixed_components(self):
        # 20 peak + 80 off-peak => RM25.248 energy, plus RM17.40 capacity/network.
        r=b.import_bill(100.,20.,'2026-01','Domestic ToU',e.analysis,include_eei=False)
        self.assertAlmostEqual(r['energy_charge_RM'],25.248)
        self.assertAlmostEqual(r['estimated_base_charges_RM'],42.648)
        r=b.import_bill(1600.,400.,'2026-01','Domestic ToU',e.analysis,include_eei=False)
        self.assertAlmostEqual(r['energy_charge_RM'],400*.3852+1200*.3443)
        self.assertAlmostEqual(r['estimated_base_charges_RM'],400*.3852+1200*.3443+1600*.174+10)
        for q in (0.,100.,500.,600.,800.,1500.,1501.):
            self.assertEqual(b.import_bill(q,0.,'2026-01','Domestic General',e.analysis)['estimated_base_charges_RM'],
                             e.analysis.indicative_domestic_general_bill(q,pd.Timestamp('2026-01'))['estimated_base_charges_RM'])
        self.assertEqual(b.import_bill(750.,0.,'2026-11','Domestic General',e.analysis)['retail_charge_RM'],0.)
        self.assertEqual(b.import_bill(750.,0.,'2027-01','Domestic General',e.analysis)['retail_charge_RM'],10.)

    def test_hand_atap_cap_and_nonenergy_floor(self):
        h,m=month()
        s=settings(programme='Solar ATAP',inverter_kwac=4.,atap_eligible=True,atap_start_month='2026-01')
        r=b.monthly_costs(h,m,s,e.analysis,capacity_kwp=4.).iloc[0]
        self.assertAlmostEqual(r.export_eligible_kwh,372.)
        self.assertAlmostEqual(r.export_credit_rm,372*.2703)
        self.assertAlmostEqual(r.with_solar_base_RM,372*.174)
        self.assertAlmostEqual(r.without_solar_base_RM,744*.4443+10.)
        self.assertEqual(r.with_eei_rebate_RM,0.)  # explicitly before unverified ATAP EEI
        r=b.monthly_costs(h,m,replace(s,inverter_kwac=.1),e.analysis,capacity_kwp=4.).iloc[0]
        self.assertAlmostEqual(r.maq_kwh,15.5)
        self.assertAlmostEqual(r.export_eligible_kwh,15.5)
        self.assertAlmostEqual(r.export_credit_rm,15.5*.2703)
        self.assertEqual(r.credit_carry_forward_rm,0.)

    def test_all_four_combinations_and_tou_provisional_allocation(self):
        h,m=month()
        for tariff in b.TARIFFS:
            for programme in b.PROGRAMMES:
                s=settings(tariff=tariff,programme=programme,inverter_kwac=4.,atap_eligible=True,atap_start_month='2026-01')
                r=b.monthly_costs(h,m,s,e.analysis,capacity_kwp=4.).iloc[0]
                self.assertAlmostEqual(r.with_peak_kwh+r.with_offpeak_kwh,372.)
                self.assertAlmostEqual(r.indicative_base_savings_RM,r.without_solar_base_RM-r.with_solar_base_RM)
                self.assertGreaterEqual(r.with_solar_base_RM,0.)
                if programme=='SELCO':
                    self.assertEqual(r.export_credit_rm,0.)
                    self.assertEqual(r.export_eligible_kwh,0.)
                else:
                    self.assertLessEqual(r.export_credit_rm,r.with_energy_charge_RM)
                    self.assertLessEqual(r.export_eligible_kwh,min(372.,r.maq_kwh))
                    if tariff=='Domestic ToU':
                        # All exports before noon: all are off-peak; no monthly averaging.
                        self.assertAlmostEqual(r.export_credit_rm,372*.2443)

    def test_atap_confirmation_commencement_expiry_and_zero_solar(self):
        h,m=month()
        s=settings(programme='Solar ATAP',inverter_kwac=4.,atap_eligible=False,atap_start_month='2026-01')
        with self.assertRaisesRegex(ValueError,'Confirm'):
            b.monthly_costs(h,m,s,e.analysis,capacity_kwp=4.)
        with self.assertRaisesRegex(ValueError,'kWac'):
            b.validate_programme(replace(s,atap_eligible=True,inverter_kwac=None))
        s=replace(s,atap_eligible=True)
        r=b.monthly_costs(h,m,s,e.analysis,capacity_kwp=0.).iloc[0]
        self.assertEqual(r.export_eligible_kwh,0.)
        expired=h.copy()
        expired['time_local']+=pd.DateOffset(years=10)
        expired['month']+=pd.DateOffset(years=10)
        # Test expiry separately from the RP4 date validity guard.
        records=[{'month':pd.Timestamp('2026-01-01'),'export_credit_rm':10.}]
        a={'financial_available':True,'annual_bill_savings_rm':110.,'annual_export_credit_rm':10.,'monthly_financial_records':records}
        p=b.investment(a,replace(s,installation_rm=1500.,maintenance_rm=0.,lifetime_years=20))
        self.assertAlmostEqual(sum(x['Export credit RM'] for x in p['investment_cashflows']),100.)
        self.assertAlmostEqual(p['simple_payback_years'],14.)
        self.assertAlmostEqual(p['net_lifetime_savings_rm_undiscounted'],600.)


if __name__=='__main__':unittest.main(verbosity=2)
