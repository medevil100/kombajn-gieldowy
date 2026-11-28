"""Portfolio cards separating manual alert thresholds from local analysis."""
from html import escape
import math

from tracking_view import time_text, level_values, number_text
from technical_events import cards_html as event_cards_html


def text(value, default='—'):
    if value is None or str(value).strip().casefold() in ('', 'none', 'nan'):
        return default
    return str(value)


def threshold_status(value):
    return {'FIRED':'Wyzwolony', 'armed':'Ustawiony'}.get(value, 'Nie ustawiono')


def fundamentals_html(view):
    if not view:
        return ''
    html = '<section class="ki-pf-analysis"><div class="ki-pf-section">Fundamenty</div>'
    summary = view.get('summary')
    if summary:
        html += '<div class="ki-pf-caption">Kwartał do ' + escape(summary['period_end']) + ' · Alpha Vantage</div>'
        if summary.get('older'):
            html += '<div class="ki-pf-caption">Dane historyczne · okres zakończył się ponad 180 dni temu.</div>'
        for field, label in (
            ('net_income', 'Wynik netto za kwartał'),
            ('cash', 'Gotówka i jej ekwiwalenty'),
            ('equity', 'Kapitał własny'),
            ('operating_cashflow', 'Przepływy operacyjne · 4 kwartały'),
        ):
            value = number_text(summary[field] / 1_000_000, 'mln USD', digits=2)
            html += '<div class="ki-pf-detail"><span>' + label + '</span><strong>' + escape(value) + '</strong></div>'
        income = 'Strata netto' if summary['net_income'] < 0 else 'Zysk netto' if summary['net_income'] > 0 else 'Wynik netto bliski zeru'
        flows = 'ujemne' if summary['operating_cashflow'] < 0 else 'dodatnie' if summary['operating_cashflow'] > 0 else 'zerowe'
        html += '<p>' + income + ' w ostatnim kwartale. Łączne przepływy operacyjne z czterech kwartałów są ' + flows + '.</p>'
        html += '<div class="ki-pf-caption">Wycena na akcję wymaga potwierdzenia liczby akcji.</div>'
    if view.get('notice'):
        html += '<div class="ki-pf-caption">' + escape(view['notice']) + '</div>'
    return html + '</section>'


def market_context_html(row):
    currency = row.get('_currency') or ''
    change = row.get('_daily_move')
    daily = 'Brak potwierdzonego zamknięcia poprzedniej sesji'
    if change:
        delta, percent = change['value'], change['percent']
        daily = (f'{delta:+.4f} {currency} ({percent:+.2f}%)').replace('.', ',')
    result = ('<div class="ki-pf-detail"><span>Zmiana dzienna</span><strong>'
              + escape(daily) + '</strong></div>')
    window = row.get('_market_52_week_range')
    range_text = 'Oczekuje na odczyt Yahoo Finance'
    as_of = ''
    if isinstance(window, dict) and window.get('currency') == currency:
        low, high = window.get('low'), window.get('high')
        if (all(isinstance(x, (int, float)) and not isinstance(x, bool)
                and math.isfinite(x) and x > 0 for x in (low, high)) and low <= high):
            range_text = number_text(low, digits=4) + ' – ' + number_text(high, currency, digits=4)
            coverage=('pełne 52 tygodnie' if window.get('coverage')=='FULL_52_WEEK'
                      else 'zakres dostępnej historii')
            samples=(' · '+escape(str(window.get('sample_count')))+' zamkniętych sesji'
                     if window.get('sample_count') is not None else '')
            as_of = ('<div class="ki-pf-caption">'+escape(str(window.get('source') or 'Yahoo Finance'))
                     +' · '+coverage+samples+' · do '+escape(time_text(window.get('as_of')))+'</div>')
    result += ('<div class="ki-pf-detail"><span>Zakres 52 tygodni</span><strong>'
               + escape(range_text) + '</strong></div>' + as_of)
    analyst = row.get('_analyst')
    target_text = 'Oczekuje na odczyt Yahoo Finance'
    source = ''
    if analyst == {}:
        target_text = 'Brak potwierdzonego celu'
    elif analyst and analyst.get('unavailable'):
        target_text = 'Źródło niedostępne · odczyt odłożony'
    elif analyst and (not currency or analyst.get('currency') == currency):
        target_text = number_text(analyst.get('price'), analyst.get('currency'), digits=2)
        source = ('<div class="ki-pf-caption">Liczba opinii: ' + escape(str(analyst['count']))
                  + ' · Yahoo Finance · odczyt ' + escape(time_text(analyst['acquired_at'])) + '</div>')
    elif analyst:
        target_text = 'Waluta celu różni się od waluty kursu'
    return (result + '<div class="ki-pf-detail"><span>Średni cel analityków</span><strong>'
            + escape(target_text) + '</strong></div>' + source)


def cards_html(rows):
    cards=[]
    for row in rows:
        def field(name):return escape(text(row.get(name)))
        change=text(row.get('Zmiana 1H'))
        direction='up' if change.startswith('+') else 'down' if change.startswith('-') else 'neutral'
        fresh=bool(row.get('_fresh'))
        label='Ostatni odczyt świeży' if fresh else 'Dane historyczne lub niepełne'
        levels=''
        for name, color in (('SL','sl'),('TP','tp')):
            levels+=('<div class="ki-pf-level '+color+'"><div>'+name+' · Twój próg</div>'
                     '<strong>'+field(name)+'</strong><small>'
                     +escape(threshold_status(row.get(name+' status')))+'</small></div>')
        analysis = row.get('_analysis_levels') or {}
        plan = analysis.get('plan') or {}
        analysis_cells = ''
        for name, value in level_values({'levels': analysis}).items():
            color = {'Wsparcie':'support','Opór':'resistance','SL':'sl','TP1':'tp','TP2':'tp'}[name]
            analysis_cells += ('<div class="ki-pf-level '+color+'"><div>'+escape(name)+'</div><strong>'
                              +escape(number_text(value,row.get('_currency') or ''))+'</strong></div>')
        analysis_note = (plan.get('reason') or 'Brak podstaw do wyliczenia poziomów.')
        if plan.get('status') == 'INDICATIVE':
            analysis_note = 'Plan kupna · poziomy orientacyjne, bez automatycznego zlecenia.'
            if plan.get('rr1') is not None:
                analysis_note += ' Zysk/ryzyko TP1: '+number_text(plan.get('rr1'),digits=2)+'.'
            if plan.get('rr1', 1) < 1:
                analysis_note += ' Potencjał TP1 mniejszy od ryzyka.'
        details=''.join('<div class="ki-pf-detail"><span>'+escape(label)+'</span><strong>'+field(key)+'</strong></div>'
                        for label,key in (('Otwarcie świecy','Otwarcie'),('Maksimum','Max'),('Minimum','Min'),
                            ('Cofnięcie od maksimum','Cofniecie %'),('Wolumen','Wolumen'),
                            ('Śr. wol. dostępnych świec','Sr. wol. 1M'),('Wolumen / średnia','Wol./Sr.'),
                            ('Spread z zapisu','Spread %')))
        indicators = row.get('_supplemental_indicators') or []
        technical = ''
        if row.get('_indicator_html'):
            technical = '<details><summary>Wskaźniki · kolory, Bollinger i poziomy</summary>' + row['_indicator_html'] + '</details>'
        elif indicators:
            technical = '<details><summary>VWAP, Stoch RSI i Fibonacci</summary>' + ''.join(
                '<div class="ki-pf-detail"><span>' + escape(item['Wskaźnik']) + '</span><strong>'
                + escape(item['Wartość']) + '</strong></div>'
                for item in indicators
            ) + '</details>'
        shared_ai=row.get('_shared_ai') or {}
        shared_ai_html=''
        if shared_ai:
            shared_ai_html=(
                '<details class="ki-pf-shared-ai"><summary>Wspólna ocena AI · '
                +escape(text(shared_ai.get('verdict_label')))+' · '
                +escape(time_text(shared_ai.get('finished_at')))+'</summary>'
                +('<p class="ki-pf-caption">Ocena została obowiązkowo przekazana do portfela bez nowego wywołania AI.</p>')
                +(shared_ai.get('narrative_html') or '<p>Brak poprawnego autorskiego uzasadnienia.</p>')
                +'</details>')
        cards.append('<article class="ki-pf-card"><div class="ki-pf-heading"><strong>'+field('Ticker')
            +'</strong><span class="'+direction+'">'+field('Zmiana 1H')+'</span>'
            '<button class="ki-pf-ai" type="button" data-ai-ticker="'+field('Ticker')+'" '
            'title="Oceń teraz przez AI">AI</button></div>'
            '<div class="ki-pf-price">'+field('Cena')+'</div>'
            '<div class="ki-pf-caption">Zmiana ceny od otwarcia świecy 1h</div>'
            '<section class="ki-pf-analysis"><div class="ki-pf-section">Moja pozycja</div>'
            '<div class="ki-pf-detail"><span>Liczba akcji</span><strong>'+field('Akcje')+'</strong></div>'
            '<div class="ki-pf-detail"><span>Cena zakupu</span><strong>'+field('Cena zakupu')+'</strong></div>'
            '<div class="ki-pf-detail"><span>Koszt zakupu w PLN</span><strong>'+field('Koszt PLN')+'</strong></div>'
            '<div class="ki-pf-detail"><span>Wartość pozycji</span><strong>'+field('Wartość pozycji')+'</strong></div>'
            '<div class="ki-pf-detail"><span>Aktualna wartość w PLN</span><strong>'+field('Wartość PLN')+'</strong></div>'
            '<div class="ki-pf-detail"><span>Wynik od zakupu</span><strong>'+field('Wynik')+'</strong></div>'
            '<div class="ki-pf-detail"><span>Wynik po przeliczeniu PLN</span><strong>'+field('Wynik PLN')+'</strong></div>'
            '<div class="ki-pf-caption">Kurs bieżącej wyceny: '+field('Kurs wyceny')+'</div>'
            '<div class="ki-pf-caption">'+escape(text((row.get('_position') or {}).get('reason')))+'</div></section>'
            +market_context_html(row)+
            row.get('_intelligence_html','')+
            (event_cards_html(row['_technical_events']) if row.get('_technical_events') is not None else '')+
            '<div class="ki-pf-badge '+('fresh' if fresh else 'old')+'">'+label+'</div>'
            '<div class="ki-pf-section">Moje progi alertów</div>'
            '<div class="ki-pf-levels">'+levels+'</div>'
            '<div class="ki-pf-caption">Odczyt: '+escape(time_text(row.get('_acquired_at')))+'</div>'
            '<section class="ki-pf-analysis"><div class="ki-pf-section">Poziomy z analizy KI</div>'
            '<div class="ki-pf-caption">'+escape(analysis.get('label','Brak danych do analizy'))+'</div>'
            '<div class="ki-pf-levels">'+analysis_cells+'</div>'
            '<div class="ki-pf-caption">'+escape(analysis_note)+'</div>'
            '<div class="ki-pf-caption">Dane analizy: '+escape(time_text(analysis.get('as_of')))+'</div></section>'
            +fundamentals_html(row.get('_fundamentals'))+
            shared_ai_html+
            technical+
            '<details><summary>Ryzyko i dane</summary><p>'+escape(text(row.get('_fresh_reason')))+'</p>'
            +details+'<p>Ryzyko z zapisanej analizy: '+field('Ryzyko')+'</p>'
            '<p>Powody: '+field('Powody')+'</p><p>Braki: '+field('Braki')+'</p>'
            '<p>Czas danych ryzyka: '+escape(time_text(row.get('_risk_at')))+'</p>'
            '<p>Świeżość bid/ask niepotwierdzona. Twoje SL/TP są ustawieniami alertów; '
            'nie są wyliczonym planem technicznym ani zleceniami giełdowymi.</p></details></article>')
    return '''<style>
    .ki-pf-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:10px;width:100%}
    .ki-pf-card{background:#182330;color:#edf2f7;border:2px solid rgba(96,165,250,.94);border-radius:10px;padding:12px;box-sizing:border-box;min-width:0;overflow-wrap:anywhere;box-shadow:0 0 0 1px rgba(96,165,250,.18),0 0 18px rgba(56,189,248,.24),inset 0 0 16px rgba(37,99,235,.08)}
    .ki-pf-heading{display:flex;justify-content:space-between;align-items:center;gap:8px}.ki-pf-heading strong{font-size:1.1rem}
    .ki-pf-heading .up{color:#86efac}.ki-pf-heading .down{color:#fda4af}.ki-pf-heading .neutral{color:#cbd5e1}
    .ki-pf-ai{border:1px solid #60a5fa;border-radius:6px;color:#bfdbfe;font-size:.78rem;font-weight:700;line-height:1;padding:7px 9px;text-decoration:none;white-space:nowrap}
    .ki-pf-ai:hover{background:#142b45;color:#fff}.ki-pf-ai:focus-visible{outline:2px solid #60a5fa;outline-offset:2px}
    .ki-pf-price{font-size:1.3rem;font-weight:700;margin-top:8px;font-variant-numeric:tabular-nums}
    .ki-pf-caption{font-size:.85rem;color:#c6d0dc;margin:5px 0}
    .ki-pf-badge{font-size:.85rem;padding:5px 7px;margin-top:8px;border-radius:5px}
    .ki-pf-badge.fresh{background:#143b2c;color:#dcfce7}.ki-pf-badge.old{background:#443713;color:#fef9c3}
    .ki-pf-levels{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:10px 0}
    .ki-pf-section{font-size:.9rem;font-weight:700;margin-top:12px}.ki-pf-analysis{border-top:2px solid #536b86;margin-top:10px}
    .ki-pf-level{padding:8px;border-radius:6px;min-width:0;border-left:3px solid;font-size:.85rem}
    .ki-pf-level strong,.ki-pf-level small{display:block;margin-top:4px}.ki-pf-level strong{font-size:1.05rem}
    .ki-pf-level.sl{background:#4c1d24;color:#ffe4e6;border-color:#fb7185}.ki-pf-level.tp{background:#143b2c;color:#dcfce7;border-color:#4ade80}
    .ki-pf-level.support{background:#142b45;color:#bfdbfe;border-color:#60a5fa}.ki-pf-level.resistance{background:#322047;color:#e9d5ff;border-color:#c084fc}
    .ki-pf-card summary{cursor:pointer;min-height:44px;padding-top:10px;color:#c6d0dc}
    .ki-pf-shared-ai{border-top:2px solid #60a5fa;margin-top:10px}.ki-pf-shared-ai summary{color:#bfdbfe;font-weight:700}
    .ki-pf-card details p{font-size:.85rem;color:#c6d0dc}.ki-pf-detail{display:flex;justify-content:space-between;gap:12px;font-size:.85rem;margin:7px 0}.ki-pf-detail strong{text-align:right}
    @media(max-width:600px){.ki-pf-grid{grid-template-columns:minmax(0,1fr)}.ki-pf-ai{min-height:26px;padding:8px 11px}}
    </style><div class="ki-pf-grid">'''+''.join(cards)+'</div>'


def interactive_cards(rows, *, key='ki_portfolio_cards'):
    """Render the compact grid and return a same-session AI click trigger."""
    import streamlit as st
    # Registration belongs to Streamlit's current runtime/component manager.
    # App sessions and AppTest instances can use different managers, so a
    # process-global renderer would be stale outside the session that made it.
    cards_component = st.components.v2.component(
        'ki_portfolio_cards_v2',
        html='''
<div id="ki-portfolio-root"></div>
''',
        js='''
export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  const root = parentElement.querySelector("#ki-portfolio-root")
  if (!root) return
  const markup = (data && data.markup) || ""
  if (root.__kiMarkup !== markup) {
    root.innerHTML = markup
    root.__kiMarkup = markup
  }
  root.onclick = event => {
    const button = event.target.closest("button[data-ai-ticker]")
    if (!button || !root.contains(button)) return
    button.disabled = true
    button.textContent = "AI…"
    setTriggerValue("ai", button.dataset.aiTicker)
  }
}
''',
    )
    return cards_component(
        key=key,
        data={'markup': cards_html(rows)},
        on_ai_change=lambda: None,
    )
