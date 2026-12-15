"""Hinata Solar: friendly journey-based Streamlit interface over finalized assessment backend.

UI release: November 2026. This module deliberately does NOT retrain or replace the
final RF–ET solar / 1-, 6-, 12-month household models. The assessment backend is the
latest local Hinata_Solar_Streamlit_V2/backend/engine.py, NOT the archived V2 backend.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
from time import perf_counter
from zoneinfo import ZoneInfo
import math
import base64
import sys
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
UI_BODY_FONT = 'Nunito Sans, Segoe UI, Arial, sans-serif'
# Streamlit, direct execution and test runners must resolve this local backend.
ROOT = Path(__file__).resolve().parent
if str(ROOT) in sys.path:
    sys.path.remove(str(ROOT))
sys.path.insert(0, str(ROOT))
from backend.engine import Settings, assess, locations, source_revision, short_term, evidence_sources, FYP_ROOT
# Each Streamlit rerun gets a private snapshot of this dashboard's helper source.
# A long-lived process may otherwise retain an older frontend_insights module.
def _load_frontend_insights():
    from types import ModuleType
    source_path = ROOT / 'frontend_insights.py'
    module = ModuleType('hinata_frontend_insights')
    module.__file__ = str(source_path)
    exec(compile(source_path.read_bytes(), str(source_path), 'exec'), module.__dict__)
    required = ('energy_assessment', 'financial_assessment')
    if not all(callable(getattr(module, name, None)) for name in required):
        raise ImportError('The local frontend_insights.py is missing required assessment helpers: ' + str(source_path))
    return module


insights = _load_frontend_insights()

ROOT = Path(__file__).resolve().parent
# FYP_ROOT is discovered by the backend from the finalized pipeline files.
RED, GREEN, GOLD, INK = '#DC2626', '#6FA8A1', '#E8B34E', '#302F2A'
PAGES = ['Configure', 'Energy Results', 'With / Without Solar', 'Investment & Export', 'Model Evidence']
PATTERNS = {'reference': 'Balanced / reference', 'daytime_tilt': 'Mostly daytime', 'evening_tilt': 'Mostly evening'}
SIZES = (2, 3, 4, 5, 6, 8, 10)
SIZE_LABELS = {2: '2 kWp · Smaller system', 3: '3 kWp · Smaller system',
               4: '4 kWp · Mid-range system', 5: '5 kWp · Mid-range system',
               6: '6 kWp · Mid-range system', 8: '8 kWp · Larger system',
               10: '10 kWp · Larger system', 'Custom': 'Custom capacity'}
TARIFF_URL = 'https://myenergystats.st.gov.my/documents/d/guest/tariff-tnb-pdf-1'
TNB_BILL_URL = 'https://www.tnb.com.my/residential/billing/'
ATAP_URL = 'https://www.seda.gov.my/reportal/atap/'
ATAP_GUIDELINES_URL = 'https://www.seda.gov.my/reportal/wp-content/uploads/2025/12/GUIDELINES-FOR-SOLAR-ACCELERATED.pdf'

st.set_page_config(page_title='Hinata Solar · Decision Support', page_icon='☀️', layout='wide', initial_sidebar_state='expanded')
# All presentation styling is centralized in assets/dashboard.css.
base_css = ROOT / 'assets' / 'dashboard.css'
if base_css.is_file():
    st.markdown('<style>' + base_css.read_text(encoding='utf-8') + '</style>', unsafe_allow_html=True)
else:
    st.warning('Presentation stylesheet unavailable: assets/dashboard.css')
# Presentation lives in assets/dashboard.css; no competing inline stylesheet.
SUN_LOGO = '<svg class="sun-logo" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="13" fill="#f2c36a" stroke="#bd563c" stroke-width="3"/><path d="M32 4v10M32 50v10M4 32h10M50 32h10M12 12l7 7M45 45l7 7M52 12l-7 7M19 45l-7 7" fill="none" stroke="#bd563c" stroke-width="3" stroke-linecap="round"/></svg>'

def painting_uri(name):
    asset = ROOT / 'assets' / name
    mime = 'image/jpeg' if asset.suffix.lower() in ('.jpg','.jpeg') else 'image/webp'
    return 'data:' + mime + ';base64,' + base64.b64encode(asset.read_bytes()).decode('ascii')




# Widget keys and draft keys are independent: Streamlit removes inputs on hidden pages.
# The version marker retires inconsistent saved sessions from older application versions.
DEFAULTS = dict(site='kuala_lumpur', capacity=4.0, count=1, pattern='reference',
                phase='Not sure', roof=30.0, roof_known=False, usable_pct=75,
                direction='Not sure', shade='Not sure', installation=15000.0,
                quote_known=True, maintenance=200.0, lifetime=25,
                consumption_basis='total', tariff='Domestic General', programme='SELCO',
                inverter_kwac=4.0, atap_eligible=False, atap_start='2026-01')
VERSION = 'hinata-rp4-atap-single-root-v2'
if st.session_state.get('ui_version') != VERSION:
    for key in list(st.session_state):
        if key.startswith(('_input_', '_bill_', '_capacity_choice', 'assessment', 'assessed_',
                           'near_term', 'evidence_samples')):
            st.session_state.pop(key, None)
    st.session_state.pop('draft', None)
    st.session_state.pop('settings', None)
    st.session_state.pop('source_revision', None)
    st.session_state.pop('journey', None)
    st.session_state.pop('bills', None)
    st.session_state.nav = 'Welcome'
    st.session_state.ui_version = VERSION
if 'draft' not in st.session_state:
    st.session_state.draft = DEFAULTS.copy()
if 'bills' not in st.session_state:
    st.session_state.bills = {}
if 'settings' not in st.session_state:
    st.session_state.settings = None
if 'nav' not in st.session_state or st.session_state.nav not in ['Welcome', *PAGES]:
    st.session_state.nav = 'Welcome'
for key, value in DEFAULTS.items():
    st.session_state.draft.setdefault(key, value)
d = st.session_state.draft
# Retired UI selector: monthly kWh uses the existing total-demand input contract.
d['consumption_basis'] = 'total'
st.session_state.pop('_input_consumption_basis', None)
for retired in ('method', 'parquet', 'preview', 'typical'):
    d.pop(retired, None)
    st.session_state.pop('_input_' + retired, None)
if not (0.5 <= float(d.get('capacity', 4.0)) <= 30):
    d['capacity'] = 4.0
    st.session_state.pop('_input_capacity', None)


def remember(name):
    st.session_state.draft[name] = st.session_state['_input_' + name]


def input_widget(name, function, label, **kwargs):
    key = '_input_' + name
    if key not in st.session_state:
        st.session_state[key] = d[name]
    return function(label, key=key, on_change=remember, args=(name,), **kwargs)


def remember_bill(month_id):
    st.session_state.bills[month_id] = st.session_state['_bill_' + month_id]


def navigate(page):
    st.session_state.nav = page


def start_journey(journey):
    if journey not in ('planning', 'existing'):
        raise ValueError('Unknown solar journey')
    if st.session_state.get('journey') != journey:
        st.session_state.pop('assessment', None)
        st.session_state.settings = None
        st.session_state.pop('near_term', None)
    st.session_state.journey = journey
    st.session_state.nav = 'Configure'


def open_configure():
    if st.session_state.get('journey') not in ('planning','existing'):
        st.session_state.journey = 'planning'
    st.session_state.nav = 'Configure'


def change_journey():
    start_journey(st.session_state['_journey_choice'])


def fmt_money(value):
    return f'RM {float(value):,.2f}' if value is not None and math.isfinite(float(value)) else 'Unavailable'


def fmt_energy(value):
    return f'{float(value):,.0f} kWh' if value is not None and math.isfinite(float(value)) else 'Unavailable'


def ratio_percent(numerator, denominator):
    return 100.0 * float(numerator) / float(denominator) if denominator is not None and float(denominator) > 0 else None


def heading(kicker, title, description=''):
    # Existing text and availability are unchanged; only the page composition differs.
    with st.container(key='page_intro'):
        if page == 'Model Evidence':
            st.markdown(f'<div class="eyebrow">{escape(kicker)}</div>', unsafe_allow_html=True)
        if page in ('Configure', 'Energy Results', 'Investment & Export', 'Model Evidence'):
            artwork = {'Configure': 'editorial_configure.webp',
                       'Energy Results': 'final_farm.webp',
                       'Investment & Export': 'final_flowers.webp',
                       'Model Evidence': 'final_animals.webp'}[page]
            scene_class = 'evidence-scene' if page == 'Model Evidence' else 'art-layer'
            st.markdown('<div class="'+scene_class+'" aria-hidden="true"><img src="'+
                        painting_uri(artwork)+'" alt=""></div>', unsafe_allow_html=True)
        if page != 'Model Evidence':
            st.markdown(f'<div class="eyebrow">{escape(kicker)}</div>', unsafe_allow_html=True)
        st.header(title)
        if description:
            st.write(description)


def chart(frame, x, series, title, unit, *, bars=False):
    """Display consistent, unit-aware Plotly charts without altering result data."""
    fig = go.Figure()
    if unit == 'RM':
        hover_value = 'RM %{y:,.2f}'
    elif unit in ('kWh', 'kWh / hour'):
        hover_value = '%{y:,.1f} ' + unit
    elif unit == 'W / kWp':
        hover_value = '%{y:,.1f} W/kWp'
    else:
        hover_value = '%{y:,.2f} ' + unit
    hover = '%{x}<br>%{fullData.name}: ' + hover_value + '<extra></extra>'
    semantic = {'demand_kwh': INK, 'solar_kwh': GOLD, 'solar_generation_kWh': GOLD,
                'grid_import_kwh': '#B45309', 'self_consumed_kwh': GREEN,
                'Grid kWh': '#B45309', 'Solar kWh': GOLD, 'Installation cost': INK}
    for col, label, color in series:
        color = semantic.get(col, color)
        if col == 'Net savings' and len(frame):
            tone = insights.signed_tone(frame[col].iloc[-1])
            color = {'positive': GREEN, 'negative': RED, 'neutral': INK}[tone]
        if col == 'without_bill_rm': color = INK
        if col == 'with_bill_rm':
            color = GREEN if insights.usable(frame, 'without_bill_rm', 'with_bill_rm') and frame.with_bill_rm.le(frame.without_bill_rm).all() else INK
        if bars:
            fig.add_trace(go.Bar(x=frame[x], y=frame[col], name=label, marker_color=color,
                                 hovertemplate=hover, marker_line_width=0))
        else:
            fig.add_trace(go.Scatter(x=frame[x], y=frame[col], name=label,
                                     mode='lines+markers', line=dict(color=color, width=2.7),
                                     marker=dict(size=4), hovertemplate=hover))
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=INK)), height=420 if bars else 355,
                      barmode='group', bargap=.29, bargroupgap=.12,
                      paper_bgcolor='#fffdfa', plot_bgcolor='#fffdfa',
                      font=dict(color=INK, family=UI_BODY_FONT, size=12),
                      margin=dict(l=18, r=14, t=54, b=55), yaxis_title=unit,
                      legend=dict(orientation='h', y=-.25, x=0), hovermode='x unified')
    fig.update_xaxes(showgrid=False, tickfont=dict(size=11), automargin=True)
    fig.update_yaxes(gridcolor='#eae9e3', rangemode='tozero', zerolinecolor='#e8e7df',
                     tickprefix='RM ' if unit == 'RM' else '', automargin=True)
    return fig


def show_chart(frame, x, series, title, unit, *, bars=False):
    st.plotly_chart(chart(frame, x, series, title, unit, bars=bars), use_container_width=True)
    explanation_panel(insights.graph_narrative(
        frame, x, series, title, unit, annual=globals().get('annual'),
        settings=globals().get('s'), selected_month=st.session_state.get('energy_selected_month')))


def chart_explanation(frame, x, series, title, unit):
    return '\n\n'.join(insights.graph_narrative(
        frame, x, series, title, unit, annual=globals().get('annual'),
        settings=globals().get('s'), selected_month=st.session_state.get('energy_selected_month'))['paragraphs'])


def show_table(frame, **kwargs):
    """Format presentation only: retain every row, column and original CSV."""
    kwargs.pop('use_container_width', None)
    kwargs.setdefault('hide_index', True)
    kwargs.setdefault('width', 'stretch')
    kwargs.setdefault('row_height', 42)
    config={}
    for name in frame.columns:
        if not pd.api.types.is_numeric_dtype(frame[name]): continue
        label=str(name).replace('_',' ').replace('kwh','kWh').replace('kwp','kWp')
        low=str(name).lower()
        if 'rm' in low and not any(t in low for t in ['rmse','normal']):
            config[name]=st.column_config.NumberColumn(label,format='RM %.2f')
        elif 'r2' in low or 'r²' in low:
            config[name]=st.column_config.NumberColumn(label,format='%.4f')
        elif 'pct' in low or '%' in low:
            config[name]=st.column_config.NumberColumn(label,format='%.1f %%')
        elif 'kwh' in low:
            config[name]=st.column_config.NumberColumn(label,format='%.1f kWh')
        elif 'w/kwp' in low:
            config[name]=st.column_config.NumberColumn(label,format='%.2f W/kWp')
        elif 'kwp' in low:
            config[name]=st.column_config.NumberColumn(label,format='%.1f kWp')
    kwargs.setdefault('column_config',config)
    styled=frame.style.set_properties(**{'background-color':'#fffdf7','color':'#343d32'})
    good=[name for name in frame.columns if pd.api.types.is_numeric_dtype(frame[name]) and any(w in str(name).lower() for w in ['savings','credit','benefit'])]
    if good:
        styled=styled.map(lambda value: ('color: #343d32' if pd.isna(value) or value == 0 else 'color: #39776F' if value > 0 else 'color: #DC2626'), subset=good)
    st.dataframe(styled,**kwargs)


def research_stamp(path):
    stat=path.stat()
    return str(path),stat.st_mtime_ns,stat.st_size


@st.cache_data(show_spinner=False, max_entries=12)
def research_table(path_string, modified_ns, size):
    return pd.read_csv(path_string)


@st.cache_data(show_spinner=False, max_entries=4)
def research_traces(solar_stamp, household_stamp):
    solar=pd.read_csv(solar_stamp[0],nrows=168,usecols=['site_id','time_local','actual_W_per_kWp','ET_RF_Weighted_Ensemble'])
    solar['time_local']=pd.to_datetime(solar.time_local)
    pieces=[]; selected=None
    for chunk in pd.read_csv(household_stamp[0],chunksize=4000,nrows=500000,
                             usecols=['history_months','model','split','customer_id','month','actual_kwh','predicted_kwh']):
        part=chunk[(chunk.history_months==1)&(chunk.model=='HistGB')&(chunk.split=='test')]
        if part.empty: continue
        if selected is None: selected=part.customer_id.iloc[0]
        pieces.append(part[part.customer_id.eq(selected)])
        if sum(len(p) for p in pieces)>=12: break
    if not pieces or sum(len(p) for p in pieces)!=12:
        raise ValueError('No complete test-household trace within the bounded research preview')
    demand=pd.concat(pieces).sort_values('month')
    demand['month']=pd.to_datetime(demand.month)
    return solar,demand


_metric_group = 0


def explanation_panel(narrative, *, heading='Understanding this graph'):
    def emphasise(text):
        return ''.join('<strong>' + escape(piece[2:-2]) + '</strong>'
                       if piece.startswith('**') and piece.endswith('**') else escape(piece)
                       for piece in re.split(r'(\*\*.*?\*\*)', str(text)))
    paragraphs = ''.join('<p>' + emphasise(text) + '</p>' for text in narrative.get('paragraphs', [])[:2])
    tone = narrative.get('tone', 'neutral')
    st.markdown('<section class="graph-explanation tone-' + tone + '" aria-label="' + escape(heading) + '">' +
                '<h4>' + escape(heading) + '</h4>' + paragraphs +
                '</section>', unsafe_allow_html=True)


def insight_cards(items, *, headings=None, footnote=None):
    # Non-chart summaries also use connected paragraphs, never per-finding boxes.
    if items or footnote:
        explanation_panel(dict(paragraphs=[text for text, _ in items[:2]],
                               disclaimer=footnote or '', tone='neutral'), heading='Understanding these results')


def metrics(items):
    global _metric_group
    _metric_group += 1
    cols = st.columns(len(items))
    for index, (col, (label, value)) in enumerate(zip(cols, items)):
        kind = insights.metric_kind(label)
        tone = 'neutral'
        if kind in ('direct',): tone = 'positive'
        if kind in ('grid', 'dependency', 'surplus', 'export'): tone = 'attention'
        if kind in ('savings', 'net', 'lifetime', 'credit'):
            raw = str(value).replace('RM ', '').replace(',', '')
            tone = insights.signed_tone(raw)
        if kind == 'payback' and annual is not None and annual.get('financial_available'):
            payback = insights.finite(annual.get('simple_payback_years'))
            tone = insights.financial_assessment(annual, s, bool(st.session_state.get('assessed_details', {}).get('quote_known')))['status']
        with col.container(key=f'kpi-{tone}-{_metric_group}-{index}'):
            st.metric(label, value, help=insights.KPI_HELP.get(kind))


def next_button(label, page):
    st.button(label, type='primary', on_click=navigate, args=(page,))


def description(message):
    st.caption(message)


def solar_use_insight(solar_kwh, used_kwh, surplus_kwh):
    return insights.solar_split(solar_kwh, used_kwh, surplus_kwh, s.programme)



def roof_capacity_estimate(roof_area_m2, usable_pct, *, panel_w=450.0, panel_area_m2=2.1):
    """Illustrative physical-fit calculation only, NEVER a roof engineering assessment."""
    if roof_area_m2 is None or roof_area_m2 <= 0 or not 0 < usable_pct <= 100:
        return 0, 0.0
    number = int(math.floor(roof_area_m2 * (usable_pct / 100.0) / panel_area_m2))
    return number, round(number * panel_w / 1000.0, 3)


def recommendation(annual, settings, *, quotation_known):
    assessment = insights.financial_assessment(annual, settings, quotation_known)
    return assessment['heading'], assessment['explanation']


def energy_assessment_summary(annual, settings, existing_owner):
    st.subheader('Solar Energy Assessment')
    parts = insights.energy_assessment(annual, settings.programme, existing_owner)
    cards = ''.join('<section class="solar-assessment-card status-' + tone + '"><h4>' +
                    escape(title) + '</h4><p>' + escape(text) + '</p></section>'
                    for title, text, tone in parts)
    st.markdown('<div class="solar-assessment-grid">' + cards + '</div>', unsafe_allow_html=True)
    st.caption('Self-consumption uses generated solar as its denominator; solar sufficiency uses household demand. Neither is an installation recommendation or a good/bad rating of grid reliance.')


def financial_assessment_card(annual, settings, quoted):
    assessment = insights.financial_assessment(annual, settings, quoted)
    tone = assessment['status']
    icon = {'positive': '✓', 'negative': '×', 'attention': '!'}[tone]
    payback = (f'{assessment["payback"]:.1f} years' if assessment['complete'] and assessment['payback'] is not None else
               'Not recovered within period' if assessment['complete'] and tone == 'negative' else 'Unavailable / not reached')
    period = str(assessment['period']) + ' years' if assessment['period'] is not None else 'Unavailable'
    values = [('Estimated payback', payback), ('Assessment period', period),
              ('Lifetime net benefit', ('RM 0.00 (rounded)' if assessment['heading'] == 'Break-Even at Sen Precision' else fmt_money(assessment['benefit'])) if assessment['complete'] else 'Unavailable')]
    facts = ''.join('<div><span>' + escape(label) + '</span><strong>' + escape(value) + '</strong></div>' for label, value in values)
    details = ''
    if assessment['complete']:
        details = ('Initial cost: ' + fmt_money(assessment['cost']) + ' · First-year net savings: ' + fmt_money(assessment['net']) +
                   ' · Cumulative savings at the end of the period: ' + fmt_money(assessment['cumulative']))
    st.markdown('<div class="recommend-card financial-assessment status-' + tone + '" role="region" aria-label="Indicative financial assessment">' +
                '<div class="eyebrow">INDICATIVE FINANCIAL ASSESSMENT</div><div class="title"><span class="assessment-status-icon" aria-hidden="true">' + icon + '</span> ' +
                escape(assessment['heading']) + '</div><p>' + escape(assessment['explanation']) + '</p>' +
                '<div class="assessment-facts">' + facts + '</div>' +
                ('<p class="assessment-details">' + escape(details) + '</p>' if details else '') +
                '<p class="assessment-next"><strong>Next step:</strong> ' + escape(assessment['next_step']) + '</p>' +
                '<small>Indicative and dependent on the selected assumptions; not a guaranteed return or instruction to install solar.</small></div>', unsafe_allow_html=True)
    return assessment


def solar_capacity_picker():
    if '_capacity_choice' not in st.session_state:
        cap = float(d['capacity'])
        st.session_state['_capacity_choice'] = int(cap) if cap in SIZES else 'Custom'

    def capacity_changed():
        chosen = st.session_state['_capacity_choice']
        if chosen != 'Custom':
            d['capacity'] = float(chosen)
            st.session_state['_input_capacity'] = float(chosen)

    choice = st.selectbox('Solar system size (kWp)', [*SIZES, 'Custom'],
                          key='_capacity_choice', format_func=lambda x: SIZE_LABELS[x],
                          on_change=capacity_changed,
                          help='kWp is the rated capacity of the whole solar system, not one panel.')
    if choice == 'Custom':
        input_widget('capacity', st.number_input, 'Custom system capacity (kWp)',
                     min_value=0.5, max_value=30.0, step=0.5, format='%.1f')
    else:
        d['capacity'] = float(choice)
    st.caption('Select a capacity to explore, not a verified roof-appropriate installation recommendation.')


def tariff_reference_and_breakdown(monthly):
    with st.container(border=True):
        st.subheader('How we estimate your TNB electricity costs')
        st.write(f"Selected: **{s.tariff} · {s.programme}**")
        st.info(annual['cost_scope'])
        st.write('General energy: 27.03 / 37.03 sen per kWh. ToU peak: 28.52 / 38.52; off-peak: 24.43 / 34.43. The higher rate applies to all imported kWh when monthly import exceeds 1,500 kWh.')
        st.caption('Capacity: 4.55 sen/kWh; network: 12.85 sen/kWh; retail: RM10 when chargeable using the existing date-dependent protection threshold. ToU peak: Monday–Friday 14:00–22:00 Malaysia time; weekends and the 15 named holidays are off-peak.')
        st.markdown(f'[Official rates]({TARIFF_URL}) · [TNB ToU and holidays](https://www.mytnb.com.my/tariff) · [ATAP guidelines]({ATAP_GUIDELINES_URL})')
        if not annual['financial_available']:
            st.warning(annual['financial_warning'])
            return
        months=list(monthly['label'])
        if st.session_state.get('tariff_detail_month') not in (None,*months):
            st.session_state.pop('tariff_detail_month',None)
        selected=st.selectbox('Select a month for detailed bill components',months,key='tariff_detail_month')
        rec=monthly.loc[monthly.label.eq(selected)].iloc[0]
        rows=[]
        for title,key in [('Energy charge','energy_charge_RM'),('Capacity charge','capacity_charge_RM'),
                          ('Network charge','network_charge_RM'),('Retail charge','retail_charge_RM'),
                          ('Less: EEI rebate (ATAP unverified; not estimated)','eei_rebate_RM')]:
            rows.append({'Charge':title,'Without solar (RM)':rec['without_'+key], 'With solar (RM)':rec['with_'+key]})
        rows.extend([{'Charge':'Less: ATAP energy credit','Without solar (RM)':0.,'With solar (RM)':rec.export_credit_rm},
                     {'Charge':'Estimated base charges','Without solar (RM)':rec.without_bill_rm,'With solar (RM)':rec.with_bill_rm}])
        show_table(pd.DataFrame(rows).round(2),hide_index=True,use_container_width=True)
        st.caption(f"Import split: {rec.with_peak_kwh:,.1f} peak + {rec.with_offpeak_kwh:,.1f} off-peak kWh. MAQ {rec.maq_kwh:,.1f} kWh; eligible export {rec.export_eligible_kwh:,.1f} kWh. Each row is calculated from this month's hours.")


def solar_atap_info(surplus_kwh):
    with st.container(border=True):
        st.subheader('Solar programme · surplus and estimated bill credits')
        metrics([('Physical solar surplus',fmt_energy(surplus_kwh)),
                 ('Eligible ATAP exports',fmt_energy(annual.get('annual_export_eligible_kwh'))),
                 ('Estimated bill credits',fmt_money(annual.get('annual_export_credit_rm')))])
        st.write('SELCO receives no export credit. Under the approved-export assumption, ATAP eligible kWh are capped every calendar month by modelled surplus, grid imports and inverter kWac × 5 hours × billing days. Credits reduce energy charges; capacity, network and retail charges remain on gross imports.')
        st.caption('No cash payout or carry-forward. ATAP ends after ten years; the investment projection removes credits at expiry. kWac is declared separately from panel kWp. Actual approval, export metering and network limits must be confirmed by TNB.')
        explanation_panel(insights.export_narrative(annual, s.programme), heading='Understanding solar surplus and export credits')
        st.info(annual['cost_scope'])
        if annual['financial_available']:
            with st.expander('View monthly solar export data', expanded=False):
                show_table(monthly[['label','surplus_kwh','maq_kwh','export_eligible_kwh','export_ineligible_kwh','export_credit_rm']].round(2),hide_index=True,use_container_width=True)
        st.markdown(f'[SEDA programme]({ATAP_URL}) · [Official guidelines]({ATAP_GUIDELINES_URL})')



# Sidebar navigation is intentionally separate from the research backend.
page = st.session_state.nav

# Scoped visual identity only: no settings, callbacks, content or calculations change.
visual_page_ids = {'Welcome': 'welcome', 'Configure': 'configure', 'Energy Results': 'energy',
                   'With / Without Solar': 'compare', 'Investment & Export': 'investment', 'Model Evidence': 'evidence'}
st.markdown('<div class="update-page" data-page="'+visual_page_ids[page]+'" aria-hidden="true"></div>' +
            ('<style>.stApp{--comparison-water:url(\''+painting_uri('comparison_sunset_river.webp')+'\')}</style>' if page == 'With / Without Solar' else ''),
            unsafe_allow_html=True)
journey = st.session_state.get('journey')
visible_pages = [p for p in PAGES if p != 'Investment & Export' or journey != 'existing']
with st.sidebar:
    st.markdown('<div class="side-brand">'+SUN_LOGO+'<span>Hinata Solar</span></div><div class="side-tagline">Residential energy intelligence</div>', unsafe_allow_html=True)
    st.markdown('<div class="side-group">YOUR WORKSPACE</div>', unsafe_allow_html=True)
    st.button('⌂  Welcome', key='sidebar_welcome', use_container_width=True,
              type='primary' if page == 'Welcome' else 'secondary',
              on_click=navigate, args=('Welcome',))
    for index, destination in enumerate(visible_pages):
        caption = ('Solar & export insights' if destination == 'Investment & Export' and journey == 'existing' else destination)
        st.button(f'{index + 1:02d}  {caption}', key='sidebar_' + destination.lower().replace(' ', '_').replace('/', ''),
                  type='primary' if page == destination else 'secondary',
                  on_click=navigate, args=(destination,), use_container_width=True)


if page != 'Welcome':
    st.markdown('<div class="hinata-header"><div class="name">'+SUN_LOGO+' Hinata Solar</div><div class="meta">Residential energy · Decision support</div></div>',unsafe_allow_html=True)
    if page=='Investment & Export':
        st.markdown('<style>.recommend-card{--recommend-painting:url(\''+painting_uri('final_flowers.webp')+'\')}</style>',unsafe_allow_html=True)


s = st.session_state.settings
hourly = monthly = annual = None
saved = st.session_state.get('assessment')
if saved is not None and s is not None:
    try:
        active_bill_ids = {month_id for month_id, _ in s.bills}
        current_bills = {key: val for key, val in st.session_state.bills.items() if key in active_bill_ids}
        assessed_bills = st.session_state.get('assessed_bills', {})
        if (st.session_state.get('assessed_draft') != dict(d) or current_bills != assessed_bills
                or st.session_state.get('assessed_journey') != journey):
            if page not in ('Welcome', 'Configure'):
                st.info('You have changed some inputs. Select Analyse my energy on Configure to refresh these results.')
        elif source_revision(s) != st.session_state.get('source_revision'):
            st.error('Assessment sources changed or are unavailable. Previous results are hidden. Please run another assessment.')
        else:
            hourly, monthly, annual = saved
    except Exception as exc:
        st.error(f'Assessment source unavailable: {exc}. Previous results are hidden.')
if annual is not None:
    monthly = monthly.copy().assign(label=monthly['month'].dt.strftime('%b %Y'))
    if page not in ('Welcome', 'Configure'):
        st.markdown(
            '<div class="status-strip"><strong>' + escape(locations()[s.site_id]) +
            '</strong><span class="sep">·</span>' + escape(f'{s.capacity_kwp:g} kWp') +
            '<span class="sep">·</span>' + escape(s.tariff) +
            '<span class="sep">·</span>' + escape(s.programme) +
            '<span class="sep">·</span>' + escape(f"{annual['forecast_start']} to {annual['forecast_end']}") +
            '</div>', unsafe_allow_html=True)
        if annual.get('financial_warning'):
            st.warning(annual['financial_warning'])

if page == 'Welcome':
    st.markdown('<style>.st-key-welcome_stage{--welcome-painting:url(\''+painting_uri('welcome_landscape.jpg')+'\')}</style>',unsafe_allow_html=True)
    with st.container(key='welcome_stage'):
        st.markdown('<h1 class="welcome-title">'+SUN_LOGO+'<span>Hinata Solar</span></h1><p class="welcome-sub">A brighter way to power your home.</p>',unsafe_allow_html=True)
        st.button('Start with my home →',key='welcome_get_started',type='primary',on_click=open_configure,use_container_width=False)

elif page == 'Configure':
    if journey not in ('planning', 'existing'):
        st.session_state.journey = 'planning'
        journey = 'planning'
    heading('01 / PREPARE YOUR ASSESSMENT', 'Tell us about your home',
            'A few details help us tailor the results. You can change the inputs and run a new assessment whenever you like.')

    with st.container(border=True):
        st.markdown('<div class="section-step">01 · SOLAR STATUS</div>', unsafe_allow_html=True)
        st.subheader('Where are you on your solar journey?')
        st.caption('Your choice determines whether installation cost and payback analysis are included.')
        if st.session_state.get('_journey_choice') != journey:
            st.session_state['_journey_choice'] = journey
        st.radio('Choose your solar status', ['planning', 'existing'], key='_journey_choice',
                 format_func=lambda val: ('I’m planning to install solar' if val == 'planning'
                                          else 'I already have solar panels'),
                 on_change=change_journey, horizontal=True)

    with st.container(border=True):
        st.markdown('<div class="section-step">02 · HOUSEHOLD DEMAND</div>', unsafe_allow_html=True)
        st.subheader('Your household electricity usage')
        st.caption('Enter your historical monthly electricity usage in kWh only, as shown on your TNB statements. Do not enter the electricity bill amount in RM. These kWh values are the inputs to the existing 1-, 6- or 12-month demand model.')
        locs = locations()
        input_widget('site', st.selectbox, 'Malaysian location', options=list(locs),
                     format_func=lambda x: locs[x])
        input_widget('count', st.selectbox, 'Number of historical bill months', options=[1, 6, 12])
        last = pd.Period(datetime.now(ZoneInfo('Asia/Kuala_Lumpur')).strftime('%Y-%m'), freq='M') - 1
        options = [str(last - i) for i in range(36)]
        if 'end' not in d or d['end'] not in options:
            d['end'] = options[0]
            st.session_state.pop('_input_end', None)
        input_widget('end', st.selectbox, 'Most recent completed bill month', options=options)
        st.markdown('**Monthly electricity consumption (kWh)**')
        st.caption('Enter consecutive complete calendar months from oldest to newest.')
        periods = pd.period_range(end=d['end'], periods=int(d['count']), freq='M')
        bill_columns = st.columns(3 if d['count'] >= 6 else (2 if d['count'] > 1 else 1), gap='medium')
        history = []
        for i, period in enumerate(periods):
            month_id = str(period)
            widget_key = '_bill_' + month_id
            if widget_key not in st.session_state:
                st.session_state[widget_key] = st.session_state.bills.get(month_id, 500.0)
            with bill_columns[i % len(bill_columns)]:
                st.markdown(f'<div class="bill-month-label">{escape(period.strftime("%b %Y"))}</div>', unsafe_allow_html=True)
                value = st.number_input(f'Consumption (kWh) · {month_id}', min_value=1.0,
                                        max_value=10000.0, step=25.0, key=widget_key,
                                        on_change=remember_bill, args=(month_id,))
            st.session_state.bills[month_id] = value
            history.append((month_id, float(value)))
        input_widget('pattern', st.selectbox, 'When is most electricity used?',
                     options=list(PATTERNS), format_func=lambda x: PATTERNS[x])
        st.caption('Daytime/evening options adjust the estimated hourly use profile, not the ML-predicted monthly totals.')
        with st.expander('Other household information (optional)'):
            input_widget('phase', st.selectbox, 'TNB connection phase',
                         options=['Not sure', 'Single-phase', 'Three-phase'],
                         help='For installation planning context only; this does not affect the tariff calculation.')

    with st.container(border=True):
        st.markdown('<div class="section-step">03 · SOLAR SYSTEM</div>', unsafe_allow_html=True)
        st.subheader('Your solar and rooftop settings')
        st.caption('Explore a system size; this is not an installer-approved capacity recommendation.')
        if journey == 'planning':
            input_widget('roof_known', st.checkbox, 'I know my approximate roof area')
            if d['roof_known']:
                input_widget('roof', st.number_input, 'Approximate total roof area (m²)',
                             min_value=1.0, max_value=10000.0, step=5.0)
                input_widget('usable_pct', st.selectbox, 'Estimated usable roof area',
                             options=[60, 75, 90],
                             format_func=lambda pct: {60: '60% · Limited by obstructions',
                                                      75: '75% · Typical planning assumption',
                                                      90: '90% · Mostly clear roof'}[pct])
                count_panels, indicative_kwp = roof_capacity_estimate(float(d['roof']), int(d['usable_pct']))
                st.markdown(f'<div class="roof-result"><span>Indicative rooftop capacity</span><strong>{indicative_kwp:.2f} kWp</strong><small>Approximately {count_panels} example panels × 450 W (2.1 m² each)</small></div>', unsafe_allow_html=True)
                st.caption('Illustration only: no structural loads, setbacks, actual panel dimensions or shading have been verified.')
        else:
            st.caption('If you already have panels, use the rated kWp from your installation documents.')
        solar_capacity_picker()
        if journey == 'planning' and d['roof_known'] and float(d['capacity']) > indicative_kwp:
            st.warning('Selected capacity exceeds this simple roof-space estimate. Ask an installer to verify suitability.')
        with st.expander('Panel direction and shading (informational only)'):
            input_widget('direction', st.selectbox, 'Panel direction',
                         options=['Not sure', 'South', 'East', 'West', 'North'])
            input_widget('shade', st.selectbox, 'Shade level',
                         options=['Not sure', 'No notable shade', 'Light shade', 'Moderate shade', 'Heavy shade'])
            st.caption('These selections do not alter the frozen solar prediction model.')

    with st.container(border=True):
        st.markdown('<div class="section-step">04 · ELECTRICITY PLAN</div>', unsafe_allow_html=True)
        st.subheader('Your tariff and solar programme')
        input_widget('tariff', st.selectbox, 'TNB electricity tariff',
                     options=['Domestic General', 'Domestic ToU'])
        input_widget('programme', st.selectbox, 'Solar programme',
                     options=['SELCO', 'Solar ATAP'],
                     format_func=lambda val: ('SELCO · Self-consumption only' if val == 'SELCO'
                                              else 'Solar ATAP · Eligible surplus bill credits'))
        st.caption('ToU participation requires TNB enrolment and compatible metering. Bill estimates exclude AFA, SST and KWTBB.')
        if d['programme'] == 'Solar ATAP':
            st.markdown('**Solar ATAP details**')
            input_widget('inverter_kwac', st.number_input, 'Inverter AC rating (kWac)',
                         min_value=0.1, max_value=100.0, step=0.1)
            start_options = [str(pd.Period('2026-01', freq='M') + i)
                             for i in range(max(1, (pd.Period(d['end'], freq='M') + 1
                                                  - pd.Period('2026-01', freq='M')).n + 1))]
            if d['atap_start'] not in start_options:
                d['atap_start'] = start_options[0]
                st.session_state.pop('_input_atap_start', None)
            input_widget('atap_start', st.selectbox, 'ATAP commencement month (assumed or actual)',
                         options=start_options)
            input_widget('atap_eligible', st.checkbox,
                         'Assume approved ATAP registration, export permission and bidirectional meter')
            st.info('ATAP estimates are conditional. EEI settlement is not verified, and capped ToU export-band allocation is provisional. These limits remain visible in the results.')
            st.caption('MAQ depends on inverter kWac, not panel kWp. Capacity and phase thresholds may require further TNB review.')

    if journey == 'planning':
        with st.container(border=True):
            st.markdown('<div class="section-step">05 · FINANCIAL INFORMATION</div>', unsafe_allow_html=True)
            st.subheader('Your potential solar investment')
            input_widget('quote_known', st.checkbox, 'I have an estimated installation quotation')
            if d['quote_known']:
                input_widget('installation', st.number_input, 'Estimated or quoted installation cost (RM)',
                             min_value=1.0, max_value=1000000.0, step=500.0,
                             help='Estimated or installer-quoted upfront expenditure for the solar installation. Providing a quotation remains optional.')
            else:
                st.caption('If you do not have a quotation, we will show energy and savings without an estimated payback.')
            two = st.columns(2, gap='medium')
            with two[0]:
                input_widget('maintenance', st.number_input, 'Annual maintenance cost (RM/year)',
                             min_value=0.0, max_value=100000.0, step=50.0,
                             help='Recurring yearly maintenance expenditure. The existing default is illustrative, not a verified market price; replace it with your own estimate.')
            with two[1]:
                input_widget('lifetime', st.number_input, 'Financial assessment period (years)',
                             min_value=1, max_value=50,
                             help='The period over which long-term savings are assessed, not the payback period or a guarantee of equipment life. The editable 25-year default is illustrative.')
            st.caption('The editable 25-year default is an illustrative assessment period; maintenance is an illustrative yearly assumption. Payback is calculated from your inputs, not entered manually.')

    st.write('')
    if st.button('Analyse my energy →', type='primary', key='run_assessment'):
        if journey == 'existing' and d['consumption_basis'] == 'grid_only':
            st.error('Cannot treat grid-only imports as total household demand. Please change the electricity input source.')
        else:
            candidate = Settings(site_id=d['site'], capacity_kwp=float(d['capacity']),
                                 bills=tuple(history), last_bill_month=d['end'], pattern=d['pattern'],
                                 installation_rm=float(d['installation']) if journey == 'planning' and d['quote_known'] else 0.0,
                                 maintenance_rm=float(d['maintenance']) if journey == 'planning' else 0.0,
                                 lifetime_years=int(d['lifetime']), tariff=d['tariff'], programme=d['programme'],
                                 inverter_kwac=float(d['inverter_kwac']) if d['programme'] == 'Solar ATAP' else None,
                                 atap_eligible=bool(d['atap_eligible']),
                                 atap_start_month=d['atap_start'] if d['programme'] == 'Solar ATAP' else None)
            st.session_state.pop('assessment', None)
            try:
                started = perf_counter()
                with st.spinner('Running your solar, household demand and electricity analysis…'):
                    result = assess(candidate)
                hr, mo, summary = result
                if not (float(summary.get('solar_kwh') or 0) > 0 and len(hr) > 0 and len(mo) == 12):
                    raise ValueError('Incomplete solar result or missing forecast months. Check model/data availability.')
                st.session_state.settings = candidate
                st.session_state.assessment = result
                st.session_state.source_revision = source_revision(candidate)
                st.session_state.assessed_draft = dict(d)
                st.session_state.assessed_bills = {month_id: st.session_state.bills[month_id] for month_id, _ in history}
                st.session_state.assessed_journey = journey
                st.session_state['energy_view'] = 'Annual Overview'
                st.session_state.assessed_details = {
                    'phase': d['phase'], 'roof': d['roof'] if d['roof_known'] else None,
                    'direction': d['direction'], 'shade': d['shade'],
                    'quote_known': bool(d['quote_known']) if journey == 'planning' else False,
                    'journey': journey, 'consumption_basis': d['consumption_basis'],
                    'duration_seconds': perf_counter() - started,
                }
                navigate('Energy Results')
                st.rerun()
            except Exception as exc:
                st.error(f'Assessment could not run: {exc}')
    st.caption('Changing settings does not automatically rerun the ML models. Select Analyse when you are ready.')

elif page != 'Model Evidence' and annual is None:
    heading('ASSESSMENT REQUIRED', 'Your results are ready to be explored',
            'First enter your household electricity details and run Analyse my energy.')
    st.info('Complete the Configure page to generate energy and electricity-cost results using the final trained models.')
    next_button('Configure my home →', 'Configure')

elif page == 'Energy Results':
    heading('02 / ENERGY OVERVIEW', 'Your home energy forecast',
            'Start with the full-year picture. Monthly and hourly details are available below when you want to explore further.')
    st.markdown('<div class="section-step">ANNUAL ESTIMATE · NEXT 12 MONTHS</div>', unsafe_allow_html=True)
    metrics([('Solar energy generated', fmt_energy(annual['solar_kwh'])),
             ('Grid electricity needed', fmt_energy(annual['grid_import_kwh'])),
             ('Estimated bill savings', fmt_money(annual.get('annual_bill_savings_rm')))])
    st.write('')
    metrics([('Household electricity demand', fmt_energy(annual['demand_kwh'])),
             ('Solar used directly at home', fmt_energy(annual['self_consumed_kwh'])),
             ('Grid dependency', f"{annual['grid_dependency_pct']:.1f}%")])
    energy_assessment_summary(annual, s, journey == 'existing')
    description('Grid dependency is the proportion of predicted household demand still supplied by TNB. Savings are indicative base-charge reductions, not guaranteed full-bill savings. Hover over a metric’s help icon for its meaning.')

    with st.container(border=True):
        st.subheader('Solar generation and household demand across the year')
        show_chart(monthly, 'label', [('solar_kwh', 'Solar generation', GOLD),
                                      ('demand_kwh', 'Household demand', GREEN)],
                   '12-month generation vs consumption', 'kWh')

    with st.container(border=True, key='solar_use_section'):
        st.subheader('Where does your solar energy go?')
        solar_chart_col, solar_details_col = st.columns([1.15, 1], gap='large')
        with solar_chart_col:
            if float(annual['solar_kwh']) > 0:
                fig = go.Figure(go.Pie(
                    labels=['Used directly at home', 'Physical solar surplus'],
                    values=[annual['self_consumed_kwh'], annual['surplus_kwh']], hole=.66,
                    marker=dict(colors=[GREEN, GOLD]),
                    textinfo='percent', textfont=dict(size=13),
                    hovertemplate='%{label}<br>%{value:,.1f} kWh (%{percent})<extra></extra>'))
                fig.update_layout(
                    height=360, paper_bgcolor='#fffdfa', plot_bgcolor='#fffdfa',
                    font=dict(color=INK, family=UI_BODY_FONT),
                    legend=dict(orientation='h', y=-.10, x=.02),
                    margin=dict(l=10, r=10, t=12, b=60),
                    annotations=[dict(text='Solar energy', x=.5, y=.5, showarrow=False,
                                      font=dict(size=15, color=INK))])
                st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
            else:
                st.info('No solar generation is estimated for this period.')
        with solar_details_col:
            st.metric('Used directly at home', fmt_energy(annual['self_consumed_kwh']))
            st.metric('Physical solar surplus', fmt_energy(annual['surplus_kwh']))
        explanation_panel(insights.solar_distribution_narrative(annual, s.programme))

    if s.programme == 'Solar ATAP':
        with st.container(border=True):
            st.subheader('Your estimated Solar ATAP credits')
            metrics([('Eligible solar exports', fmt_energy(annual.get('annual_export_eligible_kwh'))),
                     ('Estimated annual bill credits', fmt_money(annual.get('annual_export_credit_rm')))])
            description('Credits are estimates conditional on approved ATAP eligibility. They reduce bills, not generate cash income; ToU cap allocation and EEI settlement have limitations.')

    with st.container(border=True, key='monthly_energy_section'):
        st.subheader('Monthly energy breakdown')
        st.caption('Choose a specific month to inspect its hourly-modelled grid reliance and solar energy split.')
        months = list(monthly['label'])
        if st.session_state.get('energy_selected_month') not in (None, *months):
            st.session_state.pop('energy_selected_month', None)
        chosen = st.selectbox('Forecast month', months, key='energy_selected_month')
        rec = monthly.loc[monthly['label'].eq(chosen)].iloc[0]
        dependency = ratio_percent(rec['grid_import_kwh'], rec['demand_kwh'])
        metrics([('Monthly solar generation', fmt_energy(rec['solar_kwh'])),
                 ('Monthly demand', fmt_energy(rec['demand_kwh'])),
                 ('Monthly grid electricity', fmt_energy(rec['grid_import_kwh'])),
                 ('Monthly grid dependency', f'{dependency:.1f}%' if dependency is not None else 'N/A')])
        show_chart(monthly, 'label', [('solar_kwh', 'Solar', GOLD),
                                      ('demand_kwh', 'Demand', GREEN),
                                      ('grid_import_kwh', 'Grid import', RED)],
                   'Monthly energy balance · next 12 months', 'kWh')
        with st.expander('View complete monthly energy data table', expanded=False):
            show_table(monthly[['label', 'demand_kwh', 'solar_kwh', 'self_consumed_kwh',
                                  'grid_import_kwh', 'surplus_kwh']].round(2),
                         hide_index=True, use_container_width=True)

        if journey == 'planning':
            st.download_button('Download monthly energy and costs', monthly.to_csv(index=False).encode(),
                               file_name='hinata_monthly_analytics.csv', mime='text/csv')

    with st.container(border=True, key='hourly_energy_section'):
        st.subheader('Example hourly electricity profile')
        days = sorted(hourly.timestamp_local.dt.date.unique())
        day = st.selectbox('Choose a day', days, index=min(150, len(days)-1), key='hourly_inspection_day')
        frame = hourly.loc[hourly.timestamp_local.dt.date.eq(day)].copy()
        frame['clock'] = frame.timestamp_local.dt.strftime('%H:%M')
        show_chart(frame, 'clock', [('solar_kwh', 'Solar generation', GOLD),
                                    ('demand_kwh', 'Household demand', GREEN),
                                    ('grid_import_kwh', 'Grid electricity', RED)],
                   'Hourly energy flow on your selected day', 'kWh / hour')
        st.download_button('Download hourly energy results', hourly.to_csv(index=False).encode(),
                           file_name='hinata_hourly_balance.csv', mime='text/csv')

        if journey == 'planning':
            st.download_button('Download full hourly energy analysis', hourly.to_csv(index=False).encode(),
                               file_name='hinata_hourly_analytics.csv', mime='text/csv')
            description('Downloads contain estimates and assumptions, not certified meter records or official TNB bills.')

    with st.container(border=True, key='short_term_section'):
        st.subheader('Your Solar Forecast for the Next 7 Days')
        description('An optional weather-based short-term forecast, separate from the 2023 historical-weather planning scenario. It has not been independently backtested.')
        if st.button('Load / refresh short-term solar forecast'):
            st.session_state.pop('near_term', None)
            try:
                with st.spinner('Loading upcoming solar weather…'):
                    result, meta = short_term(s.site_id, s.capacity_kwp, force_refresh=True)
                st.session_state.near_term = (s.site_id, s.capacity_kwp, result, meta)
            except Exception as exc:
                st.error(f'Short-term forecast unavailable: {exc}')
        near = st.session_state.get('near_term')
        if near is not None and near[:2] == (s.site_id, s.capacity_kwp):
            _, _, result, meta = near
            try:
                age = (pd.Timestamp.now(tz='UTC') - pd.Timestamp(meta['retrieved_at_utc'])).total_seconds() / 60
            except (KeyError, ValueError):
                age = float('inf')
            if not 0 <= age <= 30:
                st.warning('Short-term forecast is older than 30 minutes. Refresh for a new estimate.')
            else:
                st.caption(f"Weather retrieved: {meta['retrieved_at_utc']} · {age:.0f} minutes ago")
                st.write(f'{result.time_local.min()} to {result.time_local.max()} · {len(result)} forecast hours')
                show_chart(result, 'time_local', [('solar_generation_kWh', 'Solar generation', GOLD)],
                           'Short-term weather-based solar forecast', 'kWh / hour')
                st.download_button('Download 7-day solar forecast', result.to_csv(index=False).encode(),
                                   file_name='hinata_short_term_solar.csv', mime='text/csv')
    next_button('Compare electricity costs →', 'With / Without Solar')

elif page == 'With / Without Solar':
    heading('03 / BILL COMPARISON', 'What difference could solar make?',
            'The same modelled household demand is compared with and without rooftop solar, using your selected tariff and programme.')
    st.markdown('<div class="hero-stat insight-' + insights.signed_tone(annual.get('annual_bill_savings_rm')) + '"><div class="label">Estimated annual electricity base-charge savings</div>'
                '<div class="number">' + escape(fmt_money(annual.get('annual_bill_savings_rm'))) + '</div>'
                '<div class="detail">The difference between the estimated cost without and with solar, across 12 months.</div></div>',
                unsafe_allow_html=True)
    c1, c2 = st.columns(2, gap='large')
    with c1:
        st.markdown('<div class="comparison-card"><div class="comparison-kicker">WITHOUT SOLAR</div><h3>Electricity supplied by the grid</h3></div>', unsafe_allow_html=True)
        st.metric('Estimated annual base charges', fmt_money(annual.get('without_bill_rm')))
        st.metric('Annual grid purchases', fmt_energy(annual['demand_kwh']))
    with c2:
        st.markdown('<div class="comparison-card comparison-solar"><div class="comparison-kicker">WITH SOLAR</div><h3>Using estimated rooftop solar</h3></div>', unsafe_allow_html=True)
        st.metric('Estimated annual base charges', fmt_money(annual.get('with_bill_rm')))
        st.metric('Annual grid purchases', fmt_energy(annual['grid_import_kwh']))
    description('Bill amounts are indicative base-charge estimates, not complete TNB invoices. ATAP comparisons exclude unverified EEI adjustment in both scenarios.')
    insight_cards(insights.annual_comparison(annual), headings=['Grid electricity purchases', 'Electricity base charges'])

    if annual['financial_available']:
        with st.container(border=True):
            st.subheader('Monthly electricity cost comparison')
            show_chart(monthly, 'label', [('without_bill_rm', 'Without solar', RED),
                                          ('with_bill_rm', 'With solar', GREEN)],
                       'Estimated monthly electricity charges', 'RM', bars=True)
    else:
        st.warning(annual.get('financial_warning') or 'Financial estimates are not available for this forecast period.')
    with st.container(border=True):
        st.subheader('Monthly grid electricity comparison')
        show_chart(monthly, 'label', [('demand_kwh', 'Without solar', RED),
                                      ('grid_import_kwh', 'With solar', GREEN)],
                   'Electricity purchased from the grid', 'kWh', bars=True)

    with st.container(border=True):
        st.subheader('How much solar capacity makes a difference?')
        scenario = annual['capacity_scenarios'].copy()
        show_chart(scenario, 'Capacity kWp', [('Grid kWh', 'Grid electricity', RED),
                                              ('Solar kWh', 'Solar generation', GOLD)],
                   'Energy trends across system sizes', 'kWh')
        with st.expander('Compare all solar capacities and financial results'):
            show_table(scenario.round(2), hide_index=True, use_container_width=True)
        description('Increasing capacity may create more surplus without proportional financial savings.')

    with st.expander('Compare different household electricity usage scenarios'):
        show_table(annual['consumption_scenarios'].round(2), hide_index=True, use_container_width=True)
    explanation_panel(insights.demand_narrative(annual['consumption_scenarios']), heading='Understanding the household demand scenarios')
    description('These are scaled sensitivity scenarios from the same prediction, not separate household ML forecasts.')
    with st.expander('View monthly electricity bill and savings table'):
        show_table(monthly[['label', 'without_bill_rm', 'with_bill_rm', 'monthly_savings_rm']].round(2),
                     hide_index=True, use_container_width=True)
        description('Monthly savings equals cost without solar minus cost with solar; annual figures sum these 12 values.')
        st.download_button('Download monthly financial analysis', monthly.to_csv(index=False).encode(),
                           file_name='hinata_monthly_financial.csv', mime='text/csv')

    if journey == 'existing':
        solar_atap_info(float(annual['surplus_kwh']))
        with st.expander('Your solar export and electricity tariff details'):
            tariff_reference_and_breakdown(monthly)
        next_button('Understand the forecasting models →', 'Model Evidence')
    else:
        next_button('Explore investment & exports →', 'Investment & Export')

elif page == 'Investment & Export':
    if journey == 'existing':
        # The existing-owner journey does not require installation/ROI questions.
        heading('YOUR INSTALLED SOLAR', 'Your energy and export insights',
                'Your current solar assessment does not require a new installation quote or investment payback.')
        metrics([('Solar generation', fmt_energy(annual['solar_kwh'])),
                 ('Used directly at home', fmt_energy(annual['self_consumed_kwh'])),
                 ('Grid dependency', f"{annual['grid_dependency_pct']:.1f}%")])
        solar_atap_info(float(annual['surplus_kwh']))
        next_button('Understand the forecasting models →', 'Model Evidence')
    else:
        heading('04 / SOLAR INVESTMENT', 'Will solar be worth it for your home?',
                'See the estimated annual financial benefit, indicative payback and potential export credits for your selected scenario.')
        details = st.session_state.get('assessed_details', {})
        quoted = bool(details.get('quote_known'))
        st.markdown('<div class="hero-stat insight-' + insights.signed_tone(annual.get('annual_bill_savings_rm')) + '"><div class="label">Estimated annual base electricity savings</div>'
                    '<div class="number">' + escape(fmt_money(annual.get('annual_bill_savings_rm'))) + '</div>'
                    '<div class="detail">Your forecasted reduction in electricity base charges before annual maintenance and upfront installation cost.</div></div>',
                    unsafe_allow_html=True)
        financial_assessment_card(annual, s, quoted)
        st.caption('This is a financial screening only. Roof safety, programme approval, tariff eligibility and installer quotes require independent confirmation.')
        if quoted:
            payback = annual.get('simple_payback_years')
            payback_text = (f'{float(payback):.1f} years' if payback is not None and math.isfinite(float(payback))
                            else 'Not recovered / unavailable')
            metrics([('Installation quotation', fmt_money(s.installation_rm)),
                     ('Annual net savings', fmt_money(annual.get('net_annual_savings_rm'))),
                     ('Simple payback', payback_text)])
            st.write('')
            metrics([('Annual maintenance', fmt_money(s.maintenance_rm)),
                     ('Undiscounted lifetime net benefit', fmt_money(annual.get('net_lifetime_savings_rm_undiscounted')))])
            description('Lifetime net benefit = projected cumulative maintenance-adjusted savings minus installation cost. This is not a discounted NPV or guaranteed return.')
            with st.container(border=True, key='payback_projection'):
                st.subheader('Explore the investment payback projection')
                years = list(range(s.lifetime_years + 1))
                frame = pd.DataFrame({
                    'Year': years,
                    'Net savings': ([0.] + [row['Cumulative savings RM'] for row in annual['investment_cashflows']]
                                    if annual['financial_available'] else [None] * len(years)),
                    'Installation cost': [s.installation_rm] * len(years),
                })
                if annual['financial_available']:
                    show_chart(frame, 'Year', [('Net savings', 'Accumulated savings', GREEN),
                                               ('Installation cost', 'Upfront quotation', RED)],
                               'Cumulative projected savings vs initial cost', 'RM')
                else:
                    st.info('Lifetime investment estimates are unavailable for the selected forecast tariff period.')
        else:
            st.info('No installation quotation was provided, so payback and investment suitability cannot be calculated. You can add it later in Configure.')

        with st.container(border=True):
            st.subheader('Solar surplus and your export programme')
            metrics([('Physical solar surplus', fmt_energy(annual['surplus_kwh'])),
                     ('Eligible ATAP exports', fmt_energy(annual.get('annual_export_eligible_kwh'))),
                     ('Estimated bill credits', fmt_money(annual.get('annual_export_credit_rm')))])
            if s.programme == 'SELCO':
                st.caption('SELCO values self-consumption. Physical surplus does not receive ATAP bill credits under your selected programme.')
            else:
                st.caption('ATAP credits reduce the electricity bill; they are not cash income. Eligible export energy and credit depend on verified limits and provisional settlement assumptions.')
            explanation_panel(insights.export_narrative(annual, s.programme), heading='Understanding solar surplus and export credits')
            with st.expander('View monthly solar surplus and export credits'):
                if annual['financial_available']:
                    show_table(monthly[['label', 'surplus_kwh', 'maq_kwh', 'export_eligible_kwh',
                                          'export_ineligible_kwh', 'export_credit_rm']].round(2),
                                 hide_index=True, use_container_width=True)
                else:
                    st.info('Export-credit financial results are unavailable for these forecast months.')
            st.caption('Physical surplus is not necessarily permitted or eligible export. ATAP requires official programme and meter approval.')

        with st.expander('How were the tariff and ATAP credits calculated?'):
            tariff_reference_and_breakdown(monthly)
            st.markdown(f'[TNB residential billing]({TNB_BILL_URL}) · [SEDA Solar ATAP]({ATAP_URL})')
        next_button('Understand the forecasting models →', 'Model Evidence')

else:  # Model Evidence
    heading('05 / MODEL EVIDENCE', 'The research behind your results',
            'Final selected models, retrospective evaluation and important limits — visible without running a household assessment.')
    a,b=st.columns(2,gap='large')
    with a,st.container(border=True):
        st.subheader('Solar forecasting')
        st.markdown('**Random Forest (75%) + Extra Trees (25%)**')
        st.write('Eleven frozen weather, radiation, time and location features estimate hourly solar generation for eight Malaysian locations. The target is PVGIS simulation, not measured household rooftop generation.')
    with b,st.container(border=True):
        st.subheader('Household demand forecasting')
        st.markdown('**1-month HistGradientBoosting · 6/12-month Extra Trees**')
        st.write('Historical bills produce twelve recursive monthly forecasts. The 6-month branch includes the validated 80% annual anchor; the 12-month branch is unanchored. Ausgrid profiles estimate hourly timing, not personalised hourly ML demand.')

    st.subheader('Verified evaluation of the selected models')
    st.caption('MAE is average absolute prediction error; RMSE gives larger errors more weight. R² is a fit statistic, not an accuracy percentage. Results below are research evaluations, not guarantees for an individual home.')
    evidence={}
    for title,path in evidence_sources().items():
        if not path.is_file():
            st.warning(f'Research evaluation file unavailable: {path.name}. No accuracy figures have been substituted.')
            continue
        try:
            data=research_table(*research_stamp(path))
            if title.startswith('Solar'):
                required={'model','scope','Hourly_MAE','Hourly_RMSE','Hourly_R2','n_hours'}
            elif '06B' in title:
                required={'history_months','selected_model','selected_Monthly_MAE_kWh','selected_12month_total_MAE_kWh','n_unseen_homes'}
            else:
                required={'history_months','split','method','Monthly_MAE_kWh','Annual_Total_MAE_kWh','n_homes'}
            if not required.issubset(data.columns):
                raise ValueError('Original evaluation schema is missing required fields')
            evidence[title]=(path,data)
        except (OSError,ValueError,KeyError) as exc:
            st.warning(f'Could not load this research table: {exc}')
    solar_eval=next((data for title,(_,data) in evidence.items() if title.startswith('Solar')),None)
    base_eval=next((data for title,(_,data) in evidence.items() if '06B' in title),None)
    anchor_eval=next((data for title,(_,data) in evidence.items() if '06C' in title),None)
    with st.container(border=True):
        st.markdown('**Solar · 2023 retrospective PVGIS reference**')
        if solar_eval is not None:
            selected=solar_eval.loc[solar_eval.model.eq('ET_RF_Weighted_Ensemble') & solar_eval.scope.isin(['seen','unseen'])]
            if selected.empty:
                st.warning('Selected ensemble evaluation rows are unavailable; no alternative model metrics are substituted.')
            else:
                view=selected[['scope','Hourly_MAE','Hourly_RMSE','Hourly_R2','n_hours']].rename(columns={
                    'scope':'Location group','Hourly_MAE':'Hourly MAE (W/kWp)',
                    'Hourly_RMSE':'Hourly RMSE (W/kWp)','Hourly_R2':'R²','n_hours':'Evaluated hours'})
                show_table(view)
                st.caption('Seen and unseen location groups remain separate. These results concern the frozen weighted ensemble against a simulated solar target, not short-term forecast backtesting.')
    with st.container(border=True):
        st.markdown('**Household · unseen Ausgrid test homes**')
        rows=[]
        if base_eval is not None:
            for item in base_eval.loc[base_eval.history_months.isin([1,12])].itertuples():
                rows.append({'History months':int(item.history_months),'Selected method':str(item.selected_model),
                             'Monthly MAE (kWh)':item.selected_Monthly_MAE_kWh,
                             '12-month total MAE (kWh)':item.selected_12month_total_MAE_kWh,
                             'Test homes':int(item.n_unseen_homes),'Evidence':'06B · unanchored'})
        if anchor_eval is not None:
            deployed=anchor_eval.loc[(anchor_eval.history_months==6)&anchor_eval.split.eq('test')&anchor_eval.method.eq('ET_AnnualAnchor_80pct')]
            for item in deployed.itertuples():
                rows.append({'History months':6,'Selected method':'Extra Trees + 80% annual anchor',
                             'Monthly MAE (kWh)':item.Monthly_MAE_kWh,
                             '12-month total MAE (kWh)':item.Annual_Total_MAE_kWh,
                             'Test homes':int(item.n_homes),'Evidence':'06C · deployed anchoring'})
        if rows:
            show_table(pd.DataFrame(rows).drop(columns=['Evidence']).sort_values('History months'))
            st.caption('The deployed 6-month row comes from the 06C anchored test evaluation. Its results are not taken from the unanchored 06B experiment. Test performance on Australian homes does not establish Malaysian household accuracy.')
        else:
            st.warning('Selected household evaluation metrics are unavailable; no proxy accuracy is shown.')

    st.subheader('Actual and predicted research examples')
    st.caption('Representative retrospective traces from the original research files, separate from your household forecast. Reads are bounded and cached against source-file revisions.')
    sample_path=FYP_ROOT/'outputs/solar_et_tuning_v2/et_tuned_2023_hourly_predictions.csv'
    demand_path=FYP_ROOT/'outputs/ausgrid_qa_v2/step06_next12_month_input/next12_monthly_predictions.csv'
    try:
        solar_sample,demand_sample=research_traces(research_stamp(sample_path),research_stamp(demand_path))
        st.session_state.evidence_samples=(solar_sample,demand_sample)
        show_chart(solar_sample,'time_local',[('actual_W_per_kWp','PVGIS target',INK),
                                              ('ET_RF_Weighted_Ensemble','Final RF–ET ensemble',GREEN)],
                   'Example solar: reference versus estimated','W / kWp')
        show_chart(demand_sample,'month',[('actual_kwh','Actual monthly demand',INK),
                                        ('predicted_kwh','1-month HistGB prediction',GREEN)],
                   'Example household demand: actual versus predicted','kWh')
    except (OSError,ValueError,KeyError) as exc:
        st.session_state.pop('evidence_samples',None)
        st.warning(f'Research traces unavailable: {exc}')

    st.subheader('What these estimates can and cannot establish')
    limits=[
        ('Solar forecasting','The PVGIS target is simulated, not measured rooftop output. Frozen panel/weather assumptions are used; roof direction, shading and structural suitability are not personalised. A licensed installer must check the site.'),
        ('Household forecasting','Monthly predictions are recursive; 1, 6 or 12 complete consecutive bills are required. The 6-month model has an 80% annual anchor. Hourly use is an estimated research profile, not a separately validated hourly prediction.'),
        ('Historical-weather planning','Annual solar uses 2023 historical weather, not a forecast of next year’s weather. Leap-day mapping is blocked without a validated source. Short-term weather forecasts are separate and have not been independently backtested.'),
        ('Malaysian generalization','Household training and hourly profiles come from Australian Ausgrid homes. Malaysian cooling demand, climate, lifestyles and individual occupancy may differ; the displayed research errors are not personalised Malaysian accuracy scores.'),
        ('Tariffs and Solar ATAP','Figures are indicative base charges, excluding AFA, SST and KWTBB. ATAP EEI settlement and capped ToU export-band allocation are unverified/provisional; TNB replacement-holiday treatment is unverified. Programme, capacity and meter approval are assumptions, not decisions made by this dashboard. Credits are bill reductions, not cash.'),
        ('Financial projections','Projections freeze first-year tariff, generation and maintenance assumptions, stop ATAP credits after ten years, and exclude inflation, financing, degradation, inverter replacement and future tariff changes. Screening recommendations are neither certified roof suitability nor guaranteed returns.')]
    for offset in range(0,len(limits),2):
        columns=st.columns(2,gap='large')
        for col,(name,message) in zip(columns,limits[offset:offset+2]):
            with col,st.container(border=True):
                st.markdown('**'+name+'**')
                st.write(message)

    with st.expander('Full original evaluation tables and secondary diagnostics'):
        if st.button('Load solar and household evaluation tables'):
            st.session_state['show_model_evidence_tables']=True
            research_table.clear()
            st.rerun()
        for index,(title,(path,data)) in enumerate(evidence.items()):
            st.markdown('**'+title+'**')
            show_table(data.round(4))
            st.download_button('Download original evaluation CSV · '+str(index+1),data.to_csv(index=False).encode(),
                               file_name=path.name,mime='text/csv',key='evaluation_csv_'+str(index))
        st.caption('06B contains unanchored selected-model/baseline comparisons; 06C keeps test/validation splits, original methods and anchor settings separate. All original columns remain available here.')



st.markdown('<div class="footer">Hinata Solar · Research-based residential energy planning · 2023 weather analogue · Indicative tariffs and conditional export credits, not official utility bills</div>', unsafe_allow_html=True)
