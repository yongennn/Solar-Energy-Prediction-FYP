"""Residential RP4 billing over final hourly energy results; never runs ML.

Policy sources and deliberately unverified invoice details are documented in
TARIFF_AND_ATAP_RULES.md. Calendar dates are actual assessment dates, not 2023.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd

POLICY_FILE = Path(__file__).resolve().parents[1] / 'data' / 'tnb_billing_policy.json'
TARIFFS = ('Domestic General', 'Domestic ToU')
PROGRAMMES = ('SELCO', 'Solar ATAP')
BASE_SCOPE = 'Indicative RP4 base charges; AFA, SST and KWTBB excluded, not assumed zero'


def policy():
    value = json.loads(POLICY_FILE.read_text(encoding='utf-8'))
    if value['version'] != 'rp4-atap-2026-11-27':
        raise ValueError('Unsupported billing policy version')
    return value


def peak_mask(times, tariff):
    t = pd.Series(pd.to_datetime(times)).reset_index(drop=True)
    if tariff not in TARIFFS:
        raise ValueError('Unsupported domestic tariff')
    if t.dt.tz is not None:
        t = t.dt.tz_convert('Asia/Kuala_Lumpur').dt.tz_localize(None)
    if tariff == 'Domestic General':
        return pd.Series(False, index=t.index)
    config = policy()
    missing = {str(y) for y in t.dt.year.unique()} - set(config['holidays'])
    if missing:
        raise ValueError('Verified ToU named-holiday calendar unavailable for ' + ', '.join(sorted(missing)))
    dates = {pd.Timestamp(d) for year in t.dt.year.unique()
             for d in config['holidays'][str(year)]}
    return ((t.dt.weekday < 5) & (t.dt.hour >= 14) & (t.dt.hour < 22)
            & ~t.dt.normalize().isin(dates))


def import_bill(q, peak, month, tariff, analysis, *, include_eei=True):
    """Retain final General arithmetic exactly; ToU changes energy charge only."""
    if not np.isfinite([q, peak]).all() or q < 0 or not 0 <= peak <= q + 1e-7:
        raise ValueError('Invalid import / peak quantities')
    if tariff not in TARIFFS:
        raise ValueError('Unsupported domestic tariff')
    base = analysis.indicative_domestic_general_bill(q, pd.Timestamp(month), include_eei=include_eei)
    if tariff == 'Domestic ToU':
        high = q > 1500
        energy = peak * (.3852 if high else .2852) + (q-peak) * (.3443 if high else .2443)
        base['estimated_base_charges_RM'] += energy - base['energy_charge_RM']
        base['energy_charge_RM'] = energy
    base.update(import_kwh=float(q), peak_kwh=float(peak), offpeak_kwh=float(q-peak))
    return base


def validate_programme(s):
    if s.tariff not in TARIFFS or s.programme not in PROGRAMMES:
        raise ValueError('Choose a supported tariff and solar programme')
    if s.programme == 'Solar ATAP':
        if s.atap_eligible is not True:
            raise ValueError('Confirm the ATAP approval, export metering and eligibility assumption before estimating credits')
        if s.inverter_kwac is None or not np.isfinite(s.inverter_kwac) or not 0 < s.inverter_kwac <= 100:
            raise ValueError('Solar ATAP requires the declared inverter AC capacity (kWac); kWp is not kWac')
        try:
            start = pd.Period(s.atap_start_month, freq='M')
        except Exception as exc:
            raise ValueError('Solar ATAP commencement month must be YYYY-MM') from exc
        if str(start) != s.atap_start_month or start < pd.Period('2026-01', freq='M'):
            raise ValueError('Solar ATAP starts on or after January 2026; enter YYYY-MM')


def monthly_costs(hourly, monthly, s, analysis, *, capacity_kwp):
    """Return same monthly financial columns plus auditable settlement details.

    ATAP totals are explicitly pre-EEI estimates: its invoice EEI adjustment has
    not been verified. ToU capped-export allocation is a disclosed proportional
    planning assumption, rather than a claimed utility settlement algorithm.
    """
    validate_programme(s)
    h = hourly.reset_index(drop=True).copy()
    mask = peak_mask(h.time_local, s.tariff).to_numpy()
    for name in ('demand_kWh', 'grid_import_kWh', 'unused_solar_kWh'):
        if not np.isfinite(h[name]).all() or (h[name] < 0).any():
            raise ValueError('Invalid hourly billing energy')
        h[name + '_peak'] = np.where(mask, h[name], 0.)
    sums = h.groupby('month').sum(numeric_only=True)
    rows = []
    for rec in monthly.itertuples(index=False):
        group = sums.loc[rec.month]
        q, surplus = float(rec.grid_import_kWh), float(rec.unused_solar_kWh)
        atap = s.programme == 'Solar ATAP'
        baseline = import_bill(float(rec.demand_kWh), float(group.demand_kWh_peak),
                               rec.month, s.tariff, analysis, include_eei=not atap)
        imported = import_bill(q, float(group.grid_import_kWh_peak), rec.month,
                               s.tariff, analysis, include_eei=not atap)
        eligible = credit = maq = eligible_peak = 0.
        period = pd.Period(rec.month, freq='M')
        active = False
        if atap:
            start = pd.Period(s.atap_start_month, freq='M')
            active = start <= period < start + 120
            # Scenario sizing keeps the explicitly entered AC/DC ratio constant.
            ac = s.inverter_kwac * capacity_kwp / s.capacity_kwp if s.capacity_kwp > 0 else 0.
            maq = ac * 5. * period.days_in_month
            eligible = min(surplus, q, maq) if active else 0.
            fraction = eligible / surplus if surplus > 0 else 0.
            eligible_peak = float(group.unused_solar_kWh_peak) * fraction
            high = q > 1500
            if s.tariff == 'Domestic General':
                valuation = eligible * (.3703 if high else .2703)
            else:
                valuation = eligible_peak * (.3852 if high else .2852) + (eligible-eligible_peak) * (.3443 if high else .2443)
            # Energy credit cannot erase import capacity/network/retail charges.
            credit = min(valuation, imported['energy_charge_RM'])
        with_cost = max(0., imported['estimated_base_charges_RM'] - credit)
        row = dict(without_solar_base_RM=baseline['estimated_base_charges_RM'],
                   with_solar_base_RM=with_cost,
                   indicative_base_savings_RM=baseline['estimated_base_charges_RM']-with_cost,
                   export_eligible_kwh=eligible, export_credit_rm=credit,
                   export_ineligible_kwh=surplus-eligible, maq_kwh=maq,
                   export_eligible_peak_kwh=eligible_peak,
                   export_eligible_offpeak_kwh=eligible-eligible_peak,
                   atap_active=active, credit_carry_forward_rm=0.,
                   tariff=s.tariff, programme=s.programme,
                   financial_status='Provisional pre-EEI ATAP base-charge estimate' if atap else 'Indicative base-charge estimate',
                   without_peak_kwh=baseline['peak_kwh'], without_offpeak_kwh=baseline['offpeak_kwh'],
                   with_peak_kwh=imported['peak_kwh'], with_offpeak_kwh=imported['offpeak_kwh'])
        for prefix, charge in [('without_', baseline), ('with_', imported)]:
            for name in ('energy_charge_RM','capacity_charge_RM','network_charge_RM',
                         'retail_charge_RM','eei_rebate_RM'):
                row[prefix + name] = charge[name]
        rows.append(row)
    result = monthly.copy()
    for col in pd.DataFrame(rows):
        result[col] = [row[col] for row in rows]
    return result


def limitations(s):
    notes = [BASE_SCOPE]
    if s.tariff == 'Domestic ToU':
        notes.append('Uses TNB\'s 15 named holiday dates only; treatment of replacement or extra holidays is unverified, so ToU estimates are provisional.')
    if s.programme == 'Solar ATAP':
        notes.append('ATAP costs and both comparison bills are before EEI: invoice-level ATAP EEI adjustment is unverified. No EEI benefit is invented. Assumes approved metered export of modeled surplus; no cash or rollover. Full calendar months only; commissioning-month partial settlement is not modeled.')
        if s.tariff == 'Domestic ToU':
            notes.append('ATAP ToU export valuation uses the export-hour energy band, pro-rata allocation of the monthly kWh cap and an import-energy-charge value cap; this allocation is provisional pending TNB confirmation.')
    return ' '.join(notes)


def investment(annual, s):
    """Repeat first-year self-use savings, but never extend ATAP beyond 10 years."""
    if not annual['financial_available']:
        return dict(simple_payback_years=None, net_lifetime_savings_rm_undiscounted=None,
                    investment_cashflows=[])
    no_credit = annual['annual_bill_savings_rm'] - annual['annual_export_credit_rm']
    months = annual['monthly_financial_records']
    flows = []
    cumulative = 0.
    payback = None
    if s.installation_rm == 0:
        payback = 0. if annual['annual_bill_savings_rm'] > s.maintenance_rm else None
    for year in range(1, s.lifetime_years+1):
        credit = 0.
        if s.programme == 'Solar ATAP':
            start = pd.Period(s.atap_start_month, freq='M')
            for month in months:
                projected = pd.Period(month['month'], freq='M') + (year-1)*12
                if start <= projected < start+120:
                    credit += month['export_credit_rm']
        net = no_credit + credit - s.maintenance_rm
        before = cumulative
        cumulative += net
        if payback is None and net > 0 and before < s.installation_rm <= cumulative:
            payback = year-1 + (s.installation_rm-before)/net
        flows.append({'Year':year,'Annual net savings RM':net,
                      'Export credit RM':credit,'Cumulative savings RM':cumulative})
    return dict(simple_payback_years=payback,
                net_lifetime_savings_rm_undiscounted=cumulative-s.installation_rm,
                investment_cashflows=flows)
