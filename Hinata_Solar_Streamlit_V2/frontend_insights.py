"""Deterministic presentation text over existing Hinata assessment outputs only."""
import math
import pandas as pd


def finite(value):
    try:
        return float(value) if math.isfinite(float(value)) else None
    except (TypeError, ValueError):
        return None


def share(part, total):
    p, t = finite(part), finite(total)
    return 100*p/t if p is not None and t is not None and t > 0 else None


def money(value):
    v = finite(value)
    return f'RM {v:,.2f}' if v is not None else 'Unavailable'


def signed_tone(value):
    v = finite(value)
    return 'neutral' if v is None or v == 0 else ('positive' if v > 0 else 'negative')


def usable(frame, *columns):
    return (not frame.empty and all(c in frame and pd.to_numeric(frame[c], errors='coerce').map(finite).notna().all() for c in columns))


def annual_peaks(frame):
    if not usable(frame, 'solar_kwh', 'demand_kwh', 'grid_import_kwh') or 'label' not in frame:
        return [('Monthly interpretations are unavailable because complete energy values are missing.', 'neutral')]
    high = frame.loc[frame.solar_kwh.idxmax()]; low = frame.loc[frame.solar_kwh.idxmin()]
    demand = frame.loc[frame.demand_kwh.idxmax()]; grid = frame.loc[frame.grid_import_kwh.idxmax()]
    return [(f'Solar generation is highest in {high.label} ({high.solar_kwh:,.0f} kWh) and lowest in {low.label} ({low.solar_kwh:,.0f} kWh).', 'neutral'),
            (f'Household demand peaks in {demand.label} ({demand.demand_kwh:,.0f} kWh); grid purchases peak in {grid.label} ({grid.grid_import_kwh:,.0f} kWh). Hourly overlap determines how much solar replaces grid electricity.', 'attention'),
            ('These annual planning estimates reuse 2023 historical weather; they are not forecasts of next year’s weather.', 'neutral')]


def monthly_context(rec, annual):
    keys = ['demand_kwh', 'solar_kwh', 'self_consumed_kwh', 'grid_import_kwh']
    if any(finite(rec.get(k)) is None for k in keys):
        return [('Complete monthly energy values are unavailable.', 'neutral')]
    out = [(f'In {rec["label"]}, your home needs {rec["demand_kwh"]:,.0f} kWh. Solar generates {rec["solar_kwh"]:,.0f} kWh, of which {rec["self_consumed_kwh"]:,.0f} kWh is used directly; {rec["grid_import_kwh"]:,.0f} kWh still comes from the grid.', 'neutral')]
    suff = share(rec['self_consumed_kwh'], rec['demand_kwh']); dep = share(rec['grid_import_kwh'], rec['demand_kwh'])
    yearly = share(annual.get('grid_import_kwh'), annual.get('demand_kwh'))
    if suff is None or dep is None:
        out.append(('With no positive household demand, solar sufficiency and grid dependency percentages are undefined.', 'neutral'))
    else:
        text = f'Direct solar supplies {suff:.1f}% of this month’s demand; grid electricity supplies {dep:.1f}%.'
        if yearly is not None:
            relation = 'higher than' if dep > yearly + .05 else 'lower than' if dep < yearly - .05 else 'approximately equal to'
            text += f' Grid dependency is {relation} the annual energy-weighted share of {yearly:.1f}%.'
        out.append((text, 'attention'))
    return out


def intervals(frame, mask):
    """Consecutive displayed hourly slots, with calendar-safe end times."""
    times = pd.to_datetime(frame['timestamp_local']).reset_index(drop=True)
    active = list(pd.Series(mask).reset_index(drop=True).fillna(False)); runs = []; start = end = None
    for t, yes in zip(times, active):
        if yes:
            if start is None:
                start = end = t
            elif t == end + pd.Timedelta(hours=1):
                end = t
            else:
                runs.append((start, end)); start = end = t
        elif start is not None:
            runs.append((start, end)); start = end = None
    if start is not None:
        runs.append((start, end))
    labels = [f'{a:%H:%M}–{b + pd.Timedelta(hours=1):%H:%M}' for a, b in runs[:3]]
    return ', '.join(labels) + (f' and {len(runs)-3} more periods' if len(runs) > 3 else '')


def hourly_context(frame):
    if not usable(frame, 'solar_kwh', 'demand_kwh', 'grid_import_kwh') or 'timestamp_local' not in frame:
        return [('Complete selected-day hourly values are unavailable.', 'neutral')]
    ordered = frame.sort_values('timestamp_local'); peak = ordered.loc[ordered.solar_kwh.idxmax()]
    first = (f'On {pd.Timestamp(peak.timestamp_local):%d %B %Y}, estimated solar generation reaches its daily peak in the {pd.Timestamp(peak.timestamp_local):%H:%M} hourly slot ({peak.solar_kwh:,.2f} kWh).'
             if peak.solar_kwh > 0 else 'No solar generation is estimated for the selected day.')
    surplus = intervals(ordered, ordered.solar_kwh > ordered.demand_kwh)
    grid = intervals(ordered, ordered.grid_import_kwh > 0)
    second = (f'Solar exceeds demand during {surplus}.' if surplus else 'Solar does not exceed household demand in the displayed hours.')
    second += (f' Grid electricity is needed during {grid}.' if grid else 'No grid imports are estimated in the displayed hours.')
    return [(first, 'neutral'), (second, 'attention'),
            ('Hourly household use is an estimated selected consumption profile scaled to predicted monthly demand, not smart-meter measurements. Solar helps directly only when generation and use overlap.', 'neutral')]


def solar_split(solar, used, surplus, programme):
    solar, used, surplus = finite(solar), finite(used), finite(surplus)
    if solar is None or used is None or surplus is None:
        return 'The solar usage split is unavailable because complete energy values are missing.'
    if solar <= 0:
        return 'No solar generation is estimated, so there is no generated-energy percentage split to report.'
    text = f'Your home directly uses {100*used/solar:.1f}% of generated solar ({used:,.0f} kWh); the remaining {100*surplus/solar:.1f}% ({surplus:,.0f} kWh) is surplus when demand is already met.'
    return text + (' SELCO gives no export bill credits for this surplus.' if programme == 'SELCO' else ' Physical surplus is not automatically eligible for Solar ATAP bill credits; approval, monthly limits and settlement assumptions apply.')


def annual_comparison(annual):
    demand, grid = finite(annual.get('demand_kwh')), finite(annual.get('grid_import_kwh'))
    out = []
    if demand is not None and grid is not None:
        reduced = demand-grid; pct = share(reduced, demand)
        out.append((f'Grid purchases change from {demand:,.0f} kWh without solar to {grid:,.0f} kWh with solar: a reduction of {reduced:,.0f} kWh'+(f' ({pct:.1f}%).' if pct is not None else '.'), signed_tone(reduced)))
    if not annual.get('financial_available'):
        out.append(('Base-charge savings are unavailable for this assessment; missing financial results are not zero savings.', 'attention'))
    else:
        savings = finite(annual.get('annual_bill_savings_rm')); before = finite(annual.get('without_bill_rm')); pct = share(savings, before)
        if savings is not None:
            wording = 'reduction' if savings >= 0 else 'increase'
            out.append((f'The estimated annual base-charge {wording} is {money(abs(savings))}'+(f' ({abs(pct):.1f}% of the without-solar estimate).' if pct is not None else '.')+' Excluded adjustments and taxes mean this is not a complete TNB bill saving.', signed_tone(savings)))
    return out


def monthly_savings(frame):
    if not usable(frame, 'monthly_savings_rm') or 'label' not in frame:
        return [('Complete monthly savings are unavailable; no best or worst month is inferred.', 'attention')]
    high = frame.loc[frame.monthly_savings_rm.idxmax()]; low = frame.loc[frame.monthly_savings_rm.idxmin()]
    pos = int((frame.monthly_savings_rm > 0).sum()); neg = int((frame.monthly_savings_rm < 0).sum()); zero = len(frame)-pos-neg
    return [(f'Highest estimated monthly saving: {high.label}, {money(high.monthly_savings_rm)}. Lowest: {low.label}, {money(low.monthly_savings_rm)}. Negative savings mean solar costs more under the selected assumptions.', 'negative' if neg else 'positive' if pos else 'neutral'),
            (f'With solar, base charges are lower in {pos} months, unchanged in {zero}, and higher in {neg}. These comparisons retain the selected tariff and programme limitations.', 'negative' if neg else 'positive' if pos else 'neutral')]


def capacity_context(frame):
    if not usable(frame, 'Capacity kWp', 'Grid kWh'):
        return [('Complete capacity scenarios are unavailable.', 'neutral')]
    f = frame.sort_values('Capacity kWp').drop_duplicates('Capacity kWp'); out = []
    if len(f) < 2:
        return out
    first, last = f.iloc[0], f.iloc[-1]
    delta = first['Grid kWh']-last['Grid kWh']
    monotonic = f['Grid kWh'].diff().dropna().le(1e-7).all()
    out.append((f'Across the displayed {first["Capacity kWp"]:g}–{last["Capacity kWp"]:g} kWp range, grid purchases fall by {delta:,.0f} kWh.' if monotonic else 'Grid purchases do not decrease consistently across the displayed capacities; inspect the detailed scenario values.', 'positive' if monotonic and delta > 0 else 'neutral'))
    if len(f) >= 3:
        a, b, c, d = f.iloc[0], f.iloc[1], f.iloc[-2], f.iloc[-1]
        early = (a['Grid kWh']-b['Grid kWh'])/(b['Capacity kWp']-a['Capacity kWp'])
        late = (c['Grid kWh']-d['Grid kWh'])/(d['Capacity kWp']-c['Capacity kWp'])
        if early > late + 1e-7 and late >= -1e-7:
            out.append((f'The {a["Capacity kWp"]:g}→{b["Capacity kWp"]:g} kWp step saves {early:,.0f} grid kWh per added kWp, compared with {late:,.0f} for {c["Capacity kWp"]:g}→{d["Capacity kWp"]:g} kWp. This shows diminishing grid-purchase reductions, not an optimum capacity or guaranteed financial return.', 'attention'))
    if usable(f, 'Surplus kWh'):
        initial, final = float(f['Surplus kWh'].iloc[0]), float(f['Surplus kWh'].iloc[-1])
        out[0] = (out[0][0] + f' Physical surplus changes from {initial:,.0f} to {final:,.0f} kWh; surplus is not automatically credited export.', out[0][1])
    if len(f) >= 3 and usable(f, 'Annual bill savings RM'):
        early_rm = (b['Annual bill savings RM']-a['Annual bill savings RM'])/(b['Capacity kWp']-a['Capacity kWp'])
        late_rm = (d['Annual bill savings RM']-c['Annual bill savings RM'])/(d['Capacity kWp']-c['Capacity kWp'])
        phrase = ' This shows diminishing additional base-charge savings.' if early_rm > late_rm and early_rm > 0 else ''
        out.append((f'Annual base-charge savings change by {money(early_rm)} per added kWp for {a["Capacity kWp"]:g}→{b["Capacity kWp"]:g} kWp, versus {money(late_rm)} for {c["Capacity kWp"]:g}→{d["Capacity kWp"]:g} kWp.' + phrase + ' This comparison does not identify an optimum capacity.', 'attention'))
    return out


def demand_context(frame):
    cols = ['Average monthly demand kWh', 'Grid dependency %', 'Annual savings RM']
    if not all(c in frame for c in cols):
        return [('Demand sensitivity results are unavailable for interpretation.', 'neutral')]
    f = frame.dropna(subset=cols).sort_values(cols[0])
    if len(f) < 2:
        return [('Complete financial demand scenarios are unavailable; no savings comparison is inferred.', 'attention')]
    a, b = f.iloc[0], f.iloc[-1]
    return [(f'At {a[cols[0]]:,.0f} versus {b[cols[0]]:,.0f} kWh average monthly demand, grid dependency is {a[cols[1]]:.1f}% versus {b[cols[1]]:.1f}%, and annual base-charge savings are {money(a[cols[2]])} versus {money(b[cols[2]])}. These are scaled sensitivity cases, not fresh demand forecasts.', 'neutral')]


def investment_context(annual, settings, quoted):
    assessment = financial_assessment(annual, settings, quoted)
    return [(assessment['explanation'], assessment['status'])]


KPI_HELP = {
    'solar': 'Estimated electricity generated by the selected system; annual planning reuses historical weather, not future measured output.',
    'demand': 'All electricity your home is estimated to need, including electricity supplied directly by solar.',
    'direct': 'Solar electricity used by your home in the same hour it is generated, reducing grid purchases.',
    'grid': 'Electricity still purchased from TNB when solar generation does not meet demand at that time.',
    'dependency': 'The share of household demand supplied by the grid; calculated from energy totals, not a simple average of monthly percentages.',
    'surplus': 'Solar generated after household demand is met in that hour; this is not automatically eligible or credited export.',
    'savings': 'Estimated electricity base-charge reduction; excluded taxes and adjustments mean this is not a complete bill saving.',
    'net': 'Estimated first-year electricity savings less recurring annual maintenance, before recovering the installation cost.',
    'payback': 'Estimated time for accumulated maintenance-adjusted savings to recover installation expenditure; not a guaranteed return.',
    'lifetime': 'Projected accumulated maintenance-adjusted savings minus initial installation cost over your selected assessment period; undiscounted.',
    'export': 'Only the surplus meeting the selected programme assumptions and monthly limits; physical surplus can be larger.',
    'credit': 'Estimated eligible export value reducing electricity charges, not a cash payment; programme and settlement limitations apply.',
    'installation': 'Your estimated or quoted upfront expenditure for the solar installation.',
    'maintenance': 'Recurring yearly maintenance expenditure; the default is illustrative, not a verified market price.',
}


def metric_kind(label):
    l = label.lower()
    for word, kind in [('payback','payback'), ('lifetime','lifetime'), ('net savings','net'), ('quotation','installation'), ('maintenance','maintenance'), ('eligible','export'), ('credit','credit'), ('surplus','surplus'), ('direct','direct'), ('dependency','dependency'), ('grid','grid'), ('demand','demand'), ('savings','savings')]:
        if word in l:
            return kind
    return 'solar' if 'solar' in l else None


def financial_assessment(annual, settings, quotation_known):
    """Classify existing cash flows; never recalculate returns or model forecasts.

    There is no dedicated RM break-even tolerance in the existing engine.
    Its existing two-decimal RM display precision defines displayed break-even,
    not a new profitability or payback benchmark.
    """
    result = dict(status='attention', heading='Further Assessment Required',
                  explanation='', next_step='Review your Configure inputs or obtain an installer quotation.',
                  payback=finite(annual.get('simple_payback_years')),
                  benefit=finite(annual.get('net_lifetime_savings_rm_undiscounted')),
                  cost=finite(getattr(settings, 'installation_rm', None)),
                  period=getattr(settings, 'lifetime_years', None),
                  net=finite(annual.get('net_annual_savings_rm')), cumulative=None, complete=False)
    if not quotation_known:
        result['heading'] = 'Installation Quotation Required'
        result['explanation'] = 'Energy and base-charge savings can be explored, but installation cost recovery cannot be assessed without a quotation.'
        return result
    if not annual.get('financial_available'):
        result['explanation'] = str(annual.get('financial_warning') or 'Supported financial estimates are unavailable for the selected configuration.')
        return result
    if result['cost'] is None or result['cost'] <= 0:
        result['explanation'] = 'A valid positive installation quotation is required for an investment assessment.'
        return result
    if result['period'] is None or result['benefit'] is None or result['net'] is None:
        result['explanation'] = 'Required lifetime or net-savings results are missing; unavailable values are not zero returns.'
        return result
    period = finite(result['period'])
    if period is None or period <= 0 or not period.is_integer():
        result['explanation'] = 'A valid assessment period in whole years is required.'
        return result
    result['period'] = int(period)
    flows = annual.get('investment_cashflows')
    if not isinstance(flows, (list, tuple)) or len(flows) != result['period']:
        result['explanation'] = 'Complete year-by-year financial results are required; a constant annual-savings shortcut is not used.'
        return result
    try:
        years = [finite(row.get('Year')) for row in flows]
        nets = [finite(row.get('Annual net savings RM')) for row in flows]
        cumulative = [finite(row.get('Cumulative savings RM')) for row in flows]
    except (AttributeError, TypeError):
        result['explanation'] = 'Year-by-year financial results are incomplete.'
        return result
    if years != list(range(1, result['period']+1)) or any(v is None for v in nets+cumulative):
        result['explanation'] = 'Complete finite financial results for every assessment year are required.'
        return result
    result['cumulative'] = cumulative[-1]
    if f'{cumulative[-1]-result["cost"]:.2f}' != f'{result["benefit"]:.2f}':
        result['explanation'] = 'Lifetime net benefit does not reconcile with the final cumulative result at displayed sen precision; review the financial results.'
        return result
    recovered = any(v >= result['cost'] for v in cumulative)
    within = result['payback'] is not None and 0 <= result['payback'] <= result['period']
    # Signed zero is the same displayed monetary outcome.
    break_even = float(f'{result["benefit"]:.2f}') == 0
    if recovered and not within and result['benefit'] > 0 and not break_even:
        result['explanation'] = 'The recorded payback does not reconcile with the year-by-year cost recovery; further assessment is required.'
        return result
    result['complete'] = True
    if break_even:
        result.update(heading='Break-Even at Sen Precision',
                      explanation=f'Over {result["period"]} years, projected lifetime net benefit rounds to RM 0.00 at the existing two-decimal display precision. There is no positive lifetime gain at that precision.',
                      next_step='Compare alternative quotations and assumptions; a break-even projection is not a guaranteed return.')
    elif result['benefit'] < 0 or not recovered or not within:
        text = (f'Installation expenditure is not estimated to be recovered within the {result["period"]}-year assessment period.'
                if not recovered or not within else
                f'Although initial expenditure is recovered earlier, the {result["period"]}-year lifetime net benefit is negative after later cash flows.')
        if all(v <= 0 for v in nets):
            text += ' Annual net savings are zero or negative in every projected year, so they cannot recover installation expenditure.'
        result.update(status='negative', heading='Financially Unfavourable', explanation=text,
                      next_step='Compare installation quotations, PV capacity scenarios, maintenance estimates and consumption scenarios; no particular capacity is prescribed.')
    else:
        result.update(status='positive', heading='Financially Favourable',
                      explanation=f'Initial expenditure is estimated to be recovered in {result["payback"]:.1f} years, within your {result["period"]}-year assessment period, with a lifetime net benefit of {money(result["benefit"])}.',
                      next_step='Confirm the quotation, site suitability and programme eligibility with a qualified installer before deciding.')
    return result


def energy_assessment(annual, programme, existing_owner=False):
    """Separate the generated-solar denominator from the household-demand denominator."""
    solar = finite(annual.get('solar_kwh')); used = finite(annual.get('self_consumed_kwh'))
    surplus = finite(annual.get('surplus_kwh')); demand = finite(annual.get('demand_kwh')); grid = finite(annual.get('grid_import_kwh'))
    utilisation = share(used, solar); coverage = share(used, demand); dependency = share(grid, demand)
    if any(v is None for v in [solar, used, surplus]):
        util = 'Complete solar utilisation values are unavailable.'
    elif solar <= 0:
        util = 'No solar generation is estimated; the solar self-consumption percentage is undefined, not 0%.'
    else:
        util = f'Of {solar:,.0f} kWh generated, your home directly uses {used:,.0f} kWh ({utilisation:.1f}% of generated solar); {surplus:,.0f} kWh is physical surplus.'
    cover = (f'Direct solar supplies {coverage:.1f}% of household demand; the grid supplies {dependency:.1f}%, or {grid:,.0f} kWh.'
             if coverage is not None and dependency is not None else 'Household coverage percentages are unavailable without positive, complete demand values.')
    cover += ' Self-consumption measures the share of generated solar used; sufficiency measures the share of household demand covered. One does not imply the other.'
    savings = finite(annual.get('annual_bill_savings_rm'))
    if not annual.get('financial_available') or savings is None:
        financial = str(annual.get('financial_warning') or 'Supported annual base-charge savings are unavailable for this configuration.')
        tone = 'attention'
    elif savings > 0:
        financial = f'Estimated annual electricity base charges fall by {money(savings)}. This excludes maintenance, installation expenditure and excluded bill adjustments.'
        tone = 'positive'
    elif savings < 0:
        financial = f'Estimated annual electricity base charges increase by {money(-savings)} under the selected assumptions.'
        tone = 'negative'
    else:
        financial = 'No annual electricity base-charge saving is estimated under the selected assumptions.'
        tone = 'neutral'
    financial += (' This describes your existing solar system, not a new installation recommendation.' if existing_owner else
                  ' Positive electricity savings alone do not establish installation feasibility; see Investment & Export for cost recovery and lifetime benefit.')
    util += (' SELCO gives no export credits for surplus.' if programme == 'SELCO' else
             ' Physical surplus is not automatically eligible for Solar ATAP credit; approval and monthly limits apply.')
    return [('Solar energy utilisation', util, 'neutral'),
            ('Household energy coverage', cover, 'neutral'),
            ('Potential financial benefits', financial, tone)]


def graph_narrative(frame, x, series, title, unit, *, annual=None, settings=None, selected_month=None):
    """Homeowner-facing interpretation of plotted data; no analytical outputs change.

    Solar chart frames contain generation, not the corresponding weather rows.
    Weather relationships are therefore general context, never attributed causes.
    Asterisks mark a small number of findings for safe frontend bold formatting.
    """
    annual = annual if annual is not None else {}
    cols = {item[0] for item in series}
    result = dict(paragraphs=[], disclaimer='', tone='neutral')
    def finish(*paragraphs, disclaimer='', tone='neutral'):
        result.update(paragraphs=list(paragraphs), disclaimer=disclaimer, tone=tone)
        return result
    def label(row):
        value = row[x]
        return str(value) if x == 'label' else pd.Timestamp(value).strftime('%d %B %Y')
    def peak(col):
        return frame.loc[frame[col].idxmax()]
    def low(col):
        return frame.loc[frame[col].idxmin()]
    if frame.empty:
        return finish('There are no complete values to interpret in this graph. An empty display does not mean that electricity use, generation or savings are zero.')
    if title == '12-month generation vs consumption':
        if not usable(frame, 'solar_kwh', 'demand_kwh', 'grid_import_kwh'):
            return finish('Complete monthly energy values are unavailable, so the annual pattern cannot be interpreted reliably.')
        sun, least, demand, grid = peak('solar_kwh'), low('solar_kwh'), peak('demand_kwh'), peak('grid_import_kwh')
        if float(frame.solar_kwh.sum()) <= 0:
            return finish('This graph compares household electricity needs with a scenario that has **no estimated solar generation**. There is no positive solar output to rank by month or to supply household use.',
                          f'Household demand peaks in **{label(demand)}**. Without solar available in this scenario, the grid must meet the displayed demand; no direct-solar saving is inferred.',
                          disclaimer='Household demand is predicted from historical kWh inputs, not measured future consumption.')
        return finish(
            f'Your panels are expected to generate the most electricity in **{label(sun)}**, offering more solar energy for your home, and the least in **{label(least)}**. Solar output can vary through the year as sunlight, cloud cover and the number of days in each month change.',
            f'Your household is expected to use the most electricity in **{label(demand)}**, while grid purchases are highest in **{label(grid)}**. Even when a month has plenty of solar generation, your home may still need grid electricity at night or when the panels cannot meet demand. Running flexible appliances, such as a washing machine, during solar-producing hours may help you use more of your own electricity and reduce purchases.',
            disclaimer='Annual solar planning reuses 2023 historical weather; it is not a forecast of next year’s weather or measured future household consumption.')
    if title == 'Monthly energy balance · next 12 months':
        if not usable(frame, 'solar_kwh', 'demand_kwh', 'self_consumed_kwh', 'grid_import_kwh'):
            return finish('The monthly balance is incomplete, so no solar coverage or grid-reliance interpretation is inferred.')
        chosen = frame.loc[frame[x].astype(str).eq(str(selected_month))]
        row = chosen.iloc[0] if not chosen.empty else frame.iloc[0]
        coverage = share(row.self_consumed_kwh, row.demand_kwh); dependency = share(row.grid_import_kwh, row.demand_kwh)
        coverage_text = (f'Direct solar supplies **{coverage:.1f}%** of this month’s demand and the grid supplies **{dependency:.1f}%**.' if coverage is not None and dependency is not None else 'With no positive household demand, percentage coverage is undefined.')
        weighted = share(annual.get('grid_import_kwh'), annual.get('demand_kwh'))
        comparison = ''
        if weighted is not None and dependency is not None:
            relation = 'higher than' if dependency > weighted+.05 else 'lower than' if dependency < weighted-.05 else 'approximately equal to'
            comparison = f' This month’s grid reliance is {relation} the annual share of {weighted:.1f}%.'
        return finish(
            f'The graph compares all forecast months; your selected month, **{label(row)}**, requires about {row.demand_kwh:,.0f} kWh. The system generates {row.solar_kwh:,.0f} kWh, with {row.self_consumed_kwh:,.0f} kWh used directly at home. {coverage_text}'+comparison,
            'Monthly electricity needs and solar output vary, and longer months also contain more days of use and generation. The most useful solar electricity is what your home can use as it is produced. Moving suitable tasks into those hours may reduce grid purchases, even without adding more panels.',
            disclaimer='Coverage is based on the selected month’s energy totals. Annual coverage uses annual totals, not an unweighted mean of monthly percentages.')
    if x == 'clock':
        if not usable(frame, 'solar_kwh', 'demand_kwh', 'grid_import_kwh') or 'timestamp_local' not in frame:
            return finish('Complete hourly values are unavailable for this day, so no timing pattern is inferred.')
        ordered = frame.sort_values('timestamp_local'); high = ordered.loc[ordered.solar_kwh.idxmax()]
        surplus = intervals(ordered, ordered.solar_kwh > ordered.demand_kwh)
        grid = intervals(ordered, ordered.grid_import_kwh > 0)
        sun = (f'Estimated solar output reaches its highest level in the **{pd.Timestamp(high.timestamp_local):%H:%M} hourly slot**.' if high.solar_kwh > 0 else 'No solar generation is estimated for this day.')
        return finish(
            f'This graph follows your home’s estimated electricity supply and use on **{pd.Timestamp(high.timestamp_local):%d %B %Y}**. '+sun+
            (f' Solar exceeds household demand during {surplus}, creating surplus after the home’s needs are met.' if surplus else 'Solar does not exceed household demand in the displayed hours, so no surplus period is shown.'),
            (f'Grid electricity is needed during **{grid}** because demand exceeds the solar available in those hours.' if grid else 'No grid imports are estimated in the displayed hours.')+
            ' If it suits your routine, moving flexible tasks into solar-producing hours may help your home use more solar directly and buy less electricity.',
            disclaimer='Hourly household use is an estimated selected consumption profile scaled to predicted monthly demand, not actual smart-meter measurements. Solar uses the historical-weather planning profile.')
    if 'solar_generation_kWh' in cols:
        if not usable(frame, 'solar_generation_kWh') or x not in frame:
            return finish('Forecast generation values are incomplete, so no near-term pattern is inferred.')
        t = pd.to_datetime(frame[x], errors='coerce')
        if t.isna().any() or t.duplicated().any():
            return finish('Forecast timestamps are incomplete or duplicated, so daily generation comparisons are withheld.')
        daily = frame.assign(_date=t.dt.date).groupby('_date').agg(total=('solar_generation_kWh','sum'), hours=('solar_generation_kWh','size'))
        complete = daily.loc[daily.hours.eq(24)]
        high = frame.loc[frame.solar_generation_kWh.idxmax()]
        if len(complete) >= 2 and complete.total.nunique() == 1:
            days = 'The complete forecast days have the same estimated solar total, so no day is singled out as having more generation.'
        elif len(complete) >= 2:
            day_high, day_low = complete.total.idxmax(), complete.total.idxmin()
            days = f'Among complete forecast days, the largest estimated solar total is on **{day_high:%d %B}** and the smallest on **{day_low:%d %B}**.'
        elif len(complete) == 1:
            days = f'Only **{complete.index[0]:%d %B}** contains a complete 24-hour day, so a highest-versus-lowest daily ranking would be misleading.'
        else:
            days = 'Only partial calendar days are available, so their totals are not ranked as though they covered equal full days.'
        peak_text = (f'The highest available hourly output is around **{pd.Timestamp(high[x]):%d %B at %H:%M}**, which may offer an opportunity to use flexible loads while solar is available.' if high.solar_generation_kWh > 0 else 'No positive solar output is estimated in the available forecast hours.')
        return finish('This graph shows the solar electricity expected over the available forecast days. '+days,
                      'Changing sunlight and cloud conditions can affect how much electricity the panels produce from day to day. '+peak_text+' Matching flexible household tasks to these solar-producing hours may help you use more of that electricity at home.',
                      disclaimer=f'The display contains {len(frame):,} available forecast hours; {int(daily.hours.ne(24).sum())} partial calendar day(s) are included. Weather forecasts can change, and this short-term prediction has not been independently backtested.')
    if {'without_bill_rm', 'with_bill_rm'} <= cols:
        if not usable(frame, 'without_bill_rm', 'with_bill_rm'):
            return finish('Supported electricity-cost values are unavailable. Missing financial estimates are not zero charges or zero savings.',tone='attention')
        savings = frame.without_bill_rm-frame.with_bill_rm
        hi, lo = frame.loc[savings.idxmax()], frame.loc[savings.idxmin()]
        total = float(savings.sum()); negative = int((savings < 0).sum())
        outcome = f'Across the displayed months, solar reduces estimated base charges by **{money(total)}**.' if total > 0 else f'Across the displayed months, solar increases estimated base charges by **{money(-total)}**.' if total < 0 else 'Across the displayed months, the two scenarios have the same total estimated base charges.'
        programme = getattr(settings,'programme','the selected programme')
        return finish('This graph shows how solar changes your home’s estimated electricity charges under the selected tariff. '+outcome+f' The highest monthly saving is in **{label(hi)}** and the lowest in **{label(lo)}**.'+(f' Solar costs more in {negative} displayed months; a negative saving is an increase in estimated expenditure.' if negative else ''),
                      'Savings vary because the amount of solar used at home, the electricity still bought from the grid and the tariff all affect the charge. A bill can remain after installation because your home still needs electricity when solar is insufficient, and applicable non-energy charges still apply. These figures compare base charges rather than the complete TNB bill.'+(' SELCO gives value through solar used at home and provides no export credit.' if programme=='SELCO' else ' Solar ATAP credits are conditional bill reductions for eligible exports, not cash payments.'),
                      disclaimer='These are indicative electricity base charges, not complete TNB bills. Existing AFA, tax, EEI and export-settlement limitations remain applicable.',tone='negative' if total < 0 else 'neutral')
    if {'demand_kwh','grid_import_kwh'} <= cols:
        if not usable(frame,'demand_kwh','grid_import_kwh'):
            return finish('Complete grid-purchase values are unavailable, so no reduction is inferred.')
        without=float(frame.demand_kwh.sum());with_solar=float(frame.grid_import_kwh.sum());reduction=without-with_solar
        change = (f'with solar, purchases are lower by **{reduction:,.0f} kWh** across the displayed months because some demand is met directly by the panels.' if reduction > 0 else
                  'the displayed scenarios have the same grid purchases, so no reduction is inferred.' if reduction == 0 else
                  f'the displayed with-solar case has **{-reduction:,.0f} kWh more grid purchases**, so a grid reduction is not claimed.')
        return finish('Without solar, the grid supplies your home’s electricity needs; '+change,
                      'Your home still turns to the grid when electricity use exceeds solar output, including at night. Surplus produced earlier in the day does not automatically cover later use. Shifting suitable tasks into daylight hours may reduce purchases further, while keeping the grid available when it is needed.',
                      disclaimer='The hourly overlap is modelled from predicted monthly demand and the selected estimated consumption profile; no additional storage is inferred.')
    if {'Grid kWh','Solar kWh'} <= cols:
        if not usable(frame,'Capacity kWp','Grid kWh','Solar kWh'):
            return finish('Complete capacity sensitivity results are unavailable for interpretation.')
        f=frame.sort_values('Capacity kWp');a,b=f.iloc[0],f.iloc[-1]
        surplus = (f' Physical surplus changes from {a["Surplus kWh"]:,.0f} to {b["Surplus kWh"]:,.0f} kWh.' if usable(f,'Surplus kWh') else '')
        extra=''
        financial = (f' The scenarios estimate annual base-charge savings of {money(a["Annual bill savings RM"])} at {a["Capacity kWp"]:g} kWp and {money(b["Annual bill savings RM"])} at {b["Capacity kWp"]:g} kWp.' if usable(f,'Annual bill savings RM') else ' Bill-saving estimates are unavailable for these scenarios.')
        if len(f)>=3:
            c,d=f.iloc[1],f.iloc[-2]
            early=(a['Grid kWh']-c['Grid kWh'])/(c['Capacity kWp']-a['Capacity kWp'])
            late=(d['Grid kWh']-b['Grid kWh'])/(b['Capacity kWp']-d['Capacity kWp'])
            if early > late+1e-7 and late >= 0:
                extra=f' The reduction per added kWp is greater for **{a["Capacity kWp"]:g}→{c["Capacity kWp"]:g} kWp** than for **{d["Capacity kWp"]:g}→{b["Capacity kWp"]:g} kWp**, so the later additions replace less grid electricity for each extra kWp.'
        return finish(f'This graph helps you compare panel sizes for the same household electricity needs and daily routine. Across the displayed **{a["Capacity kWp"]:g}–{b["Capacity kWp"]:g} kWp** range, generation changes from {a["Solar kWh"]:,.0f} to {b["Solar kWh"]:,.0f} kWh and grid purchases from {a["Grid kWh"]:,.0f} to {b["Grid kWh"]:,.0f} kWh.'+surplus,
                      'Extra panels only replace grid electricity when the home can use their output at the same time; generation beyond that need becomes surplus.'+extra+financial+' Bill savings therefore need not increase in proportion to capacity, particularly where surplus is unused or ineligible for export credits. Compare the savings and installation quotation as well as generation when considering a size.',
                      disclaimer='These are sensitivity comparisons, not a search establishing an optimal or installer-approved PV capacity.')
    if {'Net savings','Installation cost'} <= cols:
        if not usable(frame,'Net savings','Installation cost') or not annual.get('financial_available'):
            return finish('The investment projection is unavailable for the selected configuration. No payback or lifetime return is inferred from missing values.',tone='attention')
        final=float(frame['Net savings'].iloc[-1]);cost=float(frame['Installation cost'].iloc[-1]);period=int(frame[x].iloc[-1]);benefit=finite(annual.get('net_lifetime_savings_rm_undiscounted'));payback=finite(annual.get('simple_payback_years'))
        recovered=payback is not None and payback<=period
        crossing=(f'Your upfront cost is estimated to be recovered after **{payback:.1f} years**.' if recovered else f'The projected savings do **not recover the upfront cost within {period} years**.')
        lifetime=(f'The estimated net benefit over the selected period, after installation cost, is **{money(benefit)}**.' if benefit is not None else 'A verified lifetime net benefit is unavailable.')
        message=('Once the savings line passes the quotation line, further savings add to your financial benefit, provided later annual savings remain positive.' if recovered else 'This configuration is financially unfavourable over the selected period because the savings after maintenance do not cover installation. Reviewing the quotation and the capacity scenarios may help you find a better fit.')
        if recovered and benefit is not None and benefit < 0:
            message='Early cost recovery does not persist as a positive lifetime outcome: later cash flows leave a negative lifetime net benefit.'
        return finish(f'The savings line adds up your estimated electricity savings after maintenance, while the flat quotation line shows the installation cost to recover. {crossing} By year {period}, cumulative savings are {money(final)} against {money(cost)} of upfront cost.',
                      message+' '+lifetime+(' Solar ATAP export credits stop after the existing ten-year eligibility window, so annual savings can change when those credits expire.' if getattr(settings,'programme',None)=='Solar ATAP' else ''),
                      disclaimer='The graph uses the existing year-by-year cash flows. It excludes financing, inflation, degradation and replacement costs, and does not guarantee an investment return.',tone='negative' if benefit is not None and benefit<0 else 'neutral')
    if {'actual_W_per_kWp','ET_RF_Weighted_Ensemble'} <= cols:
        if not usable(frame,'actual_W_per_kWp','ET_RF_Weighted_Ensemble'):
            return finish('Complete solar reference and prediction values are unavailable for interpretation.')
        gap=float((frame.actual_W_per_kWp-frame.ET_RF_Weighted_Ensemble).abs().mean())
        return finish(f'This research example compares the final solar ensemble’s hourly predictions with a simulated PVGIS reference over **{len(frame):,} hours**. Where the lines overlap, the model follows the reference closely; visible gaps are prediction errors. For this displayed sample, the average absolute gap is **{gap:,.2f} W/kWp**.',
                      'Following the reference pattern demonstrates how the selected model reproduces the simulated solar target in this retrospective sample. It does not prove that a particular Malaysian rooftop will generate the same amount, because real orientation, shading and operating conditions may differ.',
                      disclaimer='This is a bounded retrospective research trace against simulated solar, not measured rooftop output, a universal accuracy score or near-term weather-forecast backtesting.')
    if {'actual_kwh','predicted_kwh'} <= cols:
        if not usable(frame,'actual_kwh','predicted_kwh'):
            return finish('Complete household reference and prediction values are unavailable for interpretation.')
        gap=float((frame.actual_kwh-frame.predicted_kwh).abs().mean());bias=float((frame.predicted_kwh-frame.actual_kwh).mean())
        direction='higher than' if bias>0 else 'lower than' if bias<0 else 'equal to'
        return finish(f'This graph compares recorded monthly consumption from one unseen Ausgrid test household with its **one-month-input HistGB** predictions. The lines show whether the forecast follows the recorded monthly pattern; their separation shows the size and timing of errors. In this displayed example, the average absolute difference is **{gap:,.1f} kWh per month**.',
                      f'Predictions are {direction} recorded consumption on average in this sample. Such differences illustrate why an individual forecast should be treated as an estimate rather than a known future bill. This example evaluates the one-month branch, not the six-month anchored branch or every household in the project.',
                      disclaimer='Retrospective performance on Australian Ausgrid homes does not guarantee accuracy for every Malaysian home. The graph does not provide a personalised accuracy percentage.')
    return finish('This graph displays the current calculated results for the selected assessment. Complete matching indicators needed for a more specific interpretation are unavailable, so no additional cause, saving or recommendation is inferred.')


def solar_distribution_narrative(annual, programme):
    solar,used,surplus=(finite(annual.get(k)) for k in ['solar_kwh','self_consumed_kwh','surplus_kwh'])
    if any(v is None for v in [solar,used,surplus]):
        return dict(paragraphs=['Complete solar distribution values are unavailable, so the household-use and surplus shares cannot be interpreted.'],disclaimer='',tone='neutral')
    if solar<=0:
        return dict(paragraphs=['No solar generation is estimated for this period. There is no generated energy to divide between household use and surplus, so percentage shares are undefined.'],disclaimer='',tone='neutral')
    text=f'The doughnut shows where your generated solar electricity goes: your home directly uses **{100*used/solar:.1f}%**, while **{100*surplus/solar:.1f}%** is surplus. Direct use occurs when generation meets demand in the same hour; surplus arises after that hour’s household need has already been met.'
    implications=('Under SELCO, surplus receives no export bill credit. Using suitable appliances while the panels are generating may help you use more solar at home instead of leaving it as surplus.' if programme=='SELCO' else 'Under Solar ATAP, physical surplus is only a starting point for possible bill credits: programme approval, metering, monthly quantity limits and settlement assumptions determine eligibility. Surplus is not automatically compensated, and a bill credit reduces your bill rather than providing cash. The ten-year eligibility window and provisional settlement assumptions still apply.')
    return dict(paragraphs=[text,implications],disclaimer='Solar self-consumption is a share of generated solar; it is different from the share of household electricity demand covered by solar.',tone='neutral')


def export_narrative(annual, programme):
    surplus=finite(annual.get('surplus_kwh'));eligible=finite(annual.get('annual_export_eligible_kwh'));credit=finite(annual.get('annual_export_credit_rm'))
    physical=(f'The assessment estimates **{surplus:,.0f} kWh of physical solar surplus** over the planning period.' if surplus is not None else 'The physical surplus estimate is unavailable.')
    if programme=='SELCO':
        financial='Your selected SELCO programme values solar used directly in the home and provides no Solar ATAP export credit. Surplus electricity should therefore not be counted as additional financial compensation.'
    elif not annual.get('financial_available') or eligible is None or credit is None:
        financial='Eligible export energy and credit cannot be calculated for this financial configuration. Unavailable compensation is not the same as zero physical surplus or a verified zero credit.'
    else:
        financial=f'Under the selected Solar ATAP assumptions, **{eligible:,.0f} kWh** qualifies for an estimated **{money(credit)}** of bill credit. Not all surplus necessarily qualifies: eligibility is capped monthly by surplus, grid imports and the inverter-based maximum allowable quantity, while credit cannot erase the remaining non-energy charges. Credits reduce bills rather than providing cash; programme approval, export metering, the ten-year eligibility window and provisional settlement assumptions still apply.'
    return dict(paragraphs=[physical+' Surplus is generated when the household’s demand has already been met in the same hour; it is not automatically permitted or compensated export.',financial],disclaimer='ATAP credits reduce bills, not cash payments; approval, export metering, the ten-year eligibility window and existing provisional settlement limitations remain applicable.',tone='neutral')


def demand_narrative(frame):
    cols=['Average monthly demand kWh','Grid dependency %']
    if not usable(frame,*cols) or len(frame)<2:
        return dict(paragraphs=['Complete household demand sensitivity results are unavailable, so no coverage or savings trend is inferred.'],disclaimer='',tone='neutral')
    f=frame.sort_values(cols[0]);a,b=f.iloc[0],f.iloc[-1]
    first=f'These scenarios compare different household electricity consumption levels using the same solar capacity and hourly timing profile. At **{a[cols[0]]:,.0f} versus {b[cols[0]]:,.0f} kWh average monthly demand**, the grid supplies {a[cols[1]]:.1f}% versus {b[cols[1]]:.1f}% of demand.'
    savings=(f' Estimated annual base-charge savings change from **{money(a["Annual savings RM"])} to {money(b["Annual savings RM"])}**.' if usable(f,'Annual savings RM') else ' Supported financial savings are unavailable for part or all of this comparison.')
    second='A home with higher electricity needs may use more solar directly but still buy more grid electricity because the panel size stays the same. This comparison helps you judge whether that size suits your needs; it is not a reason to use more electricity. Where practical, shifting existing use into solar-producing hours is more useful than increasing consumption.'
    return dict(paragraphs=[first+savings,second],disclaimer='These are explicit demand-scaled sensitivity cases from the existing prediction, not separately trained forecasts or an optimum consumption level.',tone='neutral')
