"""Deterministic reconstruction of multi-session scenarios from saved facts.

Planning is read-only.  Applying a reviewed plan only appends rows to the new
scenario tables; it never edits legacy observations, candles, events or jobs.
"""
import hashlib
import json
from datetime import datetime, timezone

import scenario_matrix


MIGRATION_VERSION='KI-SCENARIO-RECONSTRUCTION-20261126-v2'


def _load(raw):
    try:return json.loads(raw)
    except (TypeError,ValueError):return {}


def _positive(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and value>0


def _hash(*parts):
    return hashlib.sha256('|'.join(str(part) for part in parts).encode('utf-8')).hexdigest()


def _market(ticker):
    return 'GPW' if ticker.endswith('.WA') else 'USA'


def _stamp(value):
    parsed=datetime.fromisoformat(str(value))
    if parsed.tzinfo is None:raise ValueError('Czas historyczny bez strefy czasowej.')
    return parsed.astimezone(timezone.utc)


def _session_date(ticker,acquired_at):
    # Historical records already use exchange-session dates in daily_candles.
    # Date-only matching is deliberately conservative; uncertain midnight UTC
    # observations remain visible in diagnostics rather than being invented.
    return str(acquired_at)[:10]


def _daily_by_ticker(c,ticker):
    return [dict(row) for row in c.execute(
        'SELECT * FROM daily_candles WHERE ticker=? ORDER BY session_date',(ticker,))]


def _breakout(candles,start_session,trigger,reference):
    highs=[float(row['high']) for row in candles
           if row['session_date']<start_session and _positive(row.get('high')) and float(row['high'])<trigger]
    return max(highs) if highs else float(reference)


def _observations(c,ticker):
    rows=[]
    for row in c.execute("""SELECT id,acquired_at,payload FROM observations
        WHERE ticker=? AND interval='1h' ORDER BY acquired_at,id""",(ticker,)):
        payload=_load(row['payload']);price=payload.get('price');matrix=payload.get('price_matrix') or {}
        if not _positive(price):continue
        rows.append({'id':row['id'],'acquired_at':row['acquired_at'],'price':float(price),
                     'matrix':matrix,'payload':payload})
    return rows


def _ticker_plan(c,ticker,threshold_pct):
    observations=_observations(c,ticker);candles=_daily_by_ticker(c,ticker)
    scenarios=[];active=None;diagnostics=[]
    for observation in observations:
        if active is not None:
            invalidated=next((row for row in candles
                if row['session_date']>=active['start_session'] and _positive(row.get('close'))
                and _stamp(row['closed_at'])<=_stamp(observation['acquired_at'])
                and float(row['close'])<active['invalidation_level']),None)
            if invalidated:
                active['lifecycle_status']='CLOSED'
                active['close_reason']='INVALIDATED_BY_SESSION_CLOSE'
                active['closed_at']=invalidated['closed_at']
                active=None
        matrix=observation['matrix'];change=matrix.get('change_pct');reference=matrix.get('anchor_price')
        if active is None:
            if not _positive(reference):continue
            effective_threshold=(max(float(threshold_pct),scenario_matrix.PENNY_TRIGGER_PCT)
                                 if float(reference)<scenario_matrix.penny_price_limit(ticker)
                                 else float(threshold_pct))
            if not isinstance(change,(int,float)) or change<effective_threshold:continue
            start_session=_session_date(ticker,observation['acquired_at'])
            level=_breakout(candles,start_session,observation['price'],float(reference))
            identity=_hash(MIGRATION_VERSION,ticker,'UP',observation['acquired_at'],reference,observation['price'])
            active={'scenario_id':'scenario_reconstructed_'+identity[:24],
                    'ticker':ticker,'direction':'UP','market':_market(ticker),
                    'started_at':observation['acquired_at'],'start_session':start_session,
                    'initial_reference_price':float(reference),'initial_trigger_price':observation['price'],
                    'breakout_level':level,'breakout_at':observation['acquired_at'],
                    'invalidation_level':float(reference),'latest_price':observation['price'],
                    'peak_price':observation['price'],'source_observation_id':observation['id'],
                    'confirmations':[],'lifecycle_status':'OPEN','close_reason':None,'closed_at':None}
            scenarios.append(active)
        else:
            active['latest_price']=observation['price']
            active['peak_price']=max(active['peak_price'],observation['price'])
    for scenario in scenarios:
        for candle in candles:
            if candle['session_date']<scenario['start_session']:continue
            if scenario['closed_at'] and _stamp(candle['closed_at'])>_stamp(scenario['closed_at']):continue
            if not _positive(candle.get('close')):continue
            if float(candle['close'])>scenario['breakout_level']:
                source=next((row['id'] for row in reversed(observations)
                             if row['acquired_at']<=candle['closed_at']),None)
                scenario['confirmations'].append({
                    'session_date':candle['session_date'],'session_close':float(candle['close']),
                    'confirmed_at':candle['closed_at'],'source_observation_id':source,
                    'source_daily_candle_ticker':ticker,
                    'source_daily_candle_session':candle['session_date']})
        scenario['confirmed_sessions']=len({row['session_date'] for row in scenario['confirmations']})
        scenario['first_confirmed_session']=(scenario['confirmations'][0]['session_date']
                                              if scenario['confirmations'] else None)
        scenario['last_confirmed_session']=(scenario['confirmations'][-1]['session_date']
                                             if scenario['confirmations'] else None)
        scenario['cumulative_move_pct']=(scenario['latest_price']/scenario['initial_reference_price']-1)*100
        scenario['phase']='INVALIDATED' if scenario['lifecycle_status']=='CLOSED' else (
            'RECONSTRUCTED_REVIEW_DUE' if scenario['confirmed_sessions']>=3 else (
            'SESSION_'+str(scenario['confirmed_sessions'])+'_CONFIRMED'
            if scenario['confirmed_sessions'] else 'TECHNICAL_WATCH'))
        scenario['data_fingerprint']=_hash(MIGRATION_VERSION,ticker,scenario['started_at'],
            scenario['initial_reference_price'],scenario['initial_trigger_price'],
            *[row['session_date']+':'+str(row['session_close']) for row in scenario['confirmations']])
    if observations and not scenarios:
        diagnostics.append({'ticker':ticker,'status':'NO_QUALIFYING_SAVED_TRIGGER'})
    return scenarios,diagnostics


def build_plan(c,threshold_pct=2.0,tickers=None):
    """Read-only planner.  It issues SELECT statements only."""
    if tickers is None:
        tickers=[row[0] for row in c.execute("SELECT DISTINCT ticker FROM observations WHERE interval='1h' ORDER BY ticker")]
    all_scenarios=[];diagnostics=[]
    for ticker in tickers:
        planned,notes=_ticker_plan(c,str(ticker).upper(),float(threshold_pct))
        all_scenarios.extend(planned);diagnostics.extend(notes)
    return {'migration_version':MIGRATION_VERSION,'threshold_pct':float(threshold_pct),
            'tickers_examined':len(tickers),'scenarios':all_scenarios,'diagnostics':diagnostics,
            'summary':{'scenarios':len(all_scenarios),
                       'confirmations':sum(row['confirmed_sessions'] for row in all_scenarios),
                       'review_due':sum(row['phase']=='RECONSTRUCTED_REVIEW_DUE' for row in all_scenarios),
                       'telegram_messages':0,'provider_calls':0,'legacy_updates':0,'legacy_deletes':0}}


def apply_plan(store,plan,now=None):
    """Append an approved plan.  Safe to call repeatedly with the same plan."""
    if plan.get('migration_version')!=MIGRATION_VERSION:raise ValueError('Nieznana wersja rekonstrukcji.')
    at=(now.isoformat() if isinstance(now,datetime) else str(now)
        if now is not None else datetime.now(timezone.utc).isoformat())
    result={'scenarios_added':0,'confirmations_added':0,'events_added':0,'review_due_added':0,
            'legacy_updates':0,'legacy_deletes':0,'telegram_messages':0,'provider_calls':0}
    with store.transaction() as c:
        before_events=c.execute('SELECT count(*) FROM scenario_events').fetchone()[0]
        for item in plan.get('scenarios',[]):
            existing=c.execute('SELECT scenario_id FROM market_scenarios WHERE scenario_id=?',
                               (item['scenario_id'],)).fetchone()
            if existing:continue
            open_existing=c.execute("""SELECT scenario_id FROM market_scenarios
                WHERE ticker=? AND direction=? AND lifecycle_status='OPEN'""",
                (item['ticker'],item['direction'])).fetchone()
            if open_existing:continue
            c.execute('''INSERT INTO market_scenarios(
                scenario_id,ticker,direction,market,started_at,start_session,initial_reference_price,
                initial_trigger_price,breakout_level,breakout_at,invalidation_level,
                first_confirmed_session,last_confirmed_session,latest_price,peak_price,cumulative_move_pct,
                lifecycle_status,phase,closed_at,close_reason,algorithm_version,reconstructed,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (item['scenario_id'],item['ticker'],item['direction'],item['market'],item['started_at'],
                 item['start_session'],item['initial_reference_price'],item['initial_trigger_price'],
                 item['breakout_level'],item['breakout_at'],item['invalidation_level'],
                 item['first_confirmed_session'],item['last_confirmed_session'],item['latest_price'],
                 item['peak_price'],item['cumulative_move_pct'],item['lifecycle_status'],item['phase'],
                 item['closed_at'],item['close_reason'],
                 MIGRATION_VERSION,1,at,at))
            result['scenarios_added']+=1
            scenario_matrix._event(c,item['scenario_id'],'SCENARIO_STARTED','reconstructed:start',
                item['started_at'],{'migration_version':MIGRATION_VERSION,
                'data_fingerprint':item['data_fingerprint'],'source_observation_id':item['source_observation_id']},True)
            for confirmation in item['confirmations']:
                changed=c.execute('''INSERT OR IGNORE INTO scenario_session_confirmations(
                    scenario_id,session_date,market,session_close,breakout_level,confirmed_at,
                    source_observation_id,source_daily_candle_ticker,source_daily_candle_session,
                    reconstructed,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                    (item['scenario_id'],confirmation['session_date'],item['market'],confirmation['session_close'],
                     item['breakout_level'],confirmation['confirmed_at'],confirmation['source_observation_id'],
                     item['ticker'],confirmation['session_date'],1,at)).rowcount
                result['confirmations_added']+=changed
                scenario_matrix._event(c,item['scenario_id'],'SESSION_CONFIRMED',
                    'reconstructed:'+confirmation['session_date'],confirmation['confirmed_at'],
                    {**confirmation,'migration_version':MIGRATION_VERSION},True)
            if item['lifecycle_status']=='CLOSED':
                scenario_matrix._event(c,item['scenario_id'],'SCENARIO_CLOSED','reconstructed:close',
                    item['closed_at'],{'reason':item['close_reason'],'migration_version':MIGRATION_VERSION},True)
            if item['phase']=='RECONSTRUCTED_REVIEW_DUE':
                result['review_due_added']+=c.execute('''INSERT OR IGNORE INTO scenario_ai_milestones(
                    scenario_id,reason,milestone,state,created_at,updated_at) VALUES(?,?,?,?,?,?)''',
                    (item['scenario_id'],scenario_matrix.AI_REASON,scenario_matrix.AI_MILESTONE,
                     'RECONSTRUCTED_REVIEW_DUE',at,at)).rowcount
        result['events_added']=c.execute('SELECT count(*) FROM scenario_events').fetchone()[0]-before_events
    return result
