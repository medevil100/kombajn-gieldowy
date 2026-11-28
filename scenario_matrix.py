"""Persistent, append-only multi-session market scenarios.

Daily price references answer "what changed today".  A scenario answers
"what has happened since the original trigger".  The two identities are kept
separate so a new exchange session cannot silently replace an existing thesis.
"""
import hashlib
import json
from datetime import datetime, timezone


ALGORITHM_VERSION = 'KI-SCENARIO-MATRIX-20261126-v1'
AI_REASON = 'THREE_SESSION_CONFIRMATION'
AI_MILESTONE = 3
INITIAL_AI_REASON = 'INITIAL_MATERIAL_MOVE'
INITIAL_AI_MILESTONE = 0
PENNY_PRICE_LIMITS = {'PLN':10.0,'USD':1.0}
PENNY_TRIGGER_PCT = 5.0

SCHEMA = '''
CREATE TABLE IF NOT EXISTS market_scenarios(
 scenario_id TEXT PRIMARY KEY,
 ticker TEXT NOT NULL,
 direction TEXT NOT NULL CHECK(direction IN ('UP','DOWN')),
 market TEXT NOT NULL,
 started_at TEXT NOT NULL,
 start_session TEXT NOT NULL,
 initial_reference_price REAL NOT NULL CHECK(initial_reference_price>0),
 initial_trigger_price REAL NOT NULL CHECK(initial_trigger_price>0),
 breakout_level REAL NOT NULL CHECK(breakout_level>0),
 breakout_at TEXT NOT NULL,
 invalidation_level REAL NOT NULL CHECK(invalidation_level>0),
 first_confirmed_session TEXT,
 last_confirmed_session TEXT,
 latest_price REAL NOT NULL CHECK(latest_price>0),
 peak_price REAL NOT NULL CHECK(peak_price>0),
 cumulative_move_pct REAL NOT NULL,
 lifecycle_status TEXT NOT NULL CHECK(lifecycle_status IN ('OPEN','CLOSED')),
 phase TEXT NOT NULL,
 closed_at TEXT,
 close_reason TEXT,
 algorithm_version TEXT NOT NULL,
 reconstructed INTEGER NOT NULL DEFAULT 0 CHECK(reconstructed IN (0,1)),
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_market_scenario
 ON market_scenarios(ticker,direction) WHERE lifecycle_status='OPEN';
CREATE INDEX IF NOT EXISTS market_scenario_status
 ON market_scenarios(lifecycle_status,phase,updated_at);

CREATE TABLE IF NOT EXISTS scenario_session_confirmations(
 scenario_id TEXT NOT NULL REFERENCES market_scenarios(scenario_id),
 session_date TEXT NOT NULL,
 market TEXT NOT NULL,
 session_close REAL NOT NULL CHECK(session_close>0),
 breakout_level REAL NOT NULL CHECK(breakout_level>0),
 confirmed_at TEXT NOT NULL,
 source_observation_id INTEGER,
 source_daily_candle_ticker TEXT,
 source_daily_candle_session TEXT,
 reconstructed INTEGER NOT NULL DEFAULT 0 CHECK(reconstructed IN (0,1)),
 created_at TEXT NOT NULL,
 PRIMARY KEY(scenario_id,session_date));

CREATE TABLE IF NOT EXISTS scenario_daily_reference_state(
 ticker TEXT NOT NULL,
 session_date TEXT NOT NULL,
 previous_session_close REAL,
 previous_close_session_date TEXT,
 current_price REAL NOT NULL CHECK(current_price>0),
 daily_change_pct REAL,
 price_source TEXT,
 current_price_at TEXT NOT NULL,
 price_basis_status TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 PRIMARY KEY(ticker,session_date));

CREATE TABLE IF NOT EXISTS scenario_events(
 event_id TEXT PRIMARY KEY,
 scenario_id TEXT NOT NULL REFERENCES market_scenarios(scenario_id),
 type TEXT NOT NULL,
 occurred_at TEXT NOT NULL,
 payload_json TEXT NOT NULL,
 data_fingerprint TEXT NOT NULL,
 reconstructed INTEGER NOT NULL DEFAULT 0 CHECK(reconstructed IN (0,1)),
 created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS scenario_event_history
 ON scenario_events(scenario_id,occurred_at,type);

CREATE TABLE IF NOT EXISTS scenario_ai_milestones(
 scenario_id TEXT NOT NULL REFERENCES market_scenarios(scenario_id),
 reason TEXT NOT NULL,
 milestone INTEGER NOT NULL,
 state TEXT NOT NULL,
 job_type TEXT,
 job_id TEXT,
 last_error TEXT,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 PRIMARY KEY(scenario_id,reason,milestone));
'''


def schema(c):
    c.executescript(SCHEMA)


def _iso(value):
    if isinstance(value, datetime):
        dt=value
    else:
        dt=datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        raise ValueError('Czas scenariusza musi zawierac strefe czasowa.')
    return dt.astimezone(timezone.utc).isoformat(timespec='microseconds')


def _positive(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and value>0


def _json(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def _hash(*parts):
    return hashlib.sha256('|'.join(str(part) for part in parts).encode('utf-8')).hexdigest()


def _market(ticker):
    return 'GPW' if str(ticker).upper().endswith('.WA') else 'USA'


def penny_price_limit(ticker,currency=None):
    code=str(currency or '').upper()
    if code in PENNY_PRICE_LIMITS:return PENNY_PRICE_LIMITS[code]
    return PENNY_PRICE_LIMITS['PLN' if str(ticker).upper().endswith('.WA') else 'USD']


def _basis_ready(matrix,snapshot):
    basis=(matrix.get('price_basis') or snapshot.get('price_basis') or {})
    status=str(basis.get('status') or matrix.get('reference_status') or '').upper()
    return not bool(basis.get('blocked')) and status=='READY'


def _event(c,scenario_id,event_type,identity,occurred_at,payload,reconstructed=False):
    fingerprint=_hash(_json(payload))
    event_id='scenario_event_'+_hash(scenario_id,event_type,identity,fingerprint)[:32]
    c.execute('''INSERT OR IGNORE INTO scenario_events(
        event_id,scenario_id,type,occurred_at,payload_json,data_fingerprint,reconstructed,created_at)
        VALUES(?,?,?,?,?,?,?,?)''',
        (event_id,scenario_id,event_type,_iso(occurred_at),_json(payload),fingerprint,
         int(bool(reconstructed)),_iso(occurred_at)))
    return event_id


def _latest_observation_id(c,ticker,at):
    row=c.execute('''SELECT id FROM observations
        WHERE ticker=? AND acquired_at<=? ORDER BY acquired_at DESC,id DESC LIMIT 1''',(ticker,at)).fetchone()
    return row['id'] if row else None


def _breakout_level(c,ticker,session_date,trigger,reference):
    rows=c.execute('''SELECT high FROM daily_candles
        WHERE ticker=? AND session_date<? ORDER BY session_date DESC LIMIT 252''',
        (ticker,session_date)).fetchall()
    known=[float(row['high']) for row in rows if _positive(row['high']) and float(row['high'])<trigger]
    if known:return max(known)
    return reference


def _phase(confirmed,milestone_state=None,weakened=False):
    if milestone_state=='DEFERRED_BUDGET':return 'AI_DEFERRED'
    if milestone_state in ('QUEUED','RUNNING'):return 'AI_DUE'
    if milestone_state in ('DONE','PARTIAL','MANUAL_RAW'):return 'AI_REVIEWED'
    if confirmed>=AI_MILESTONE:return 'AI_DUE'
    if weakened:return 'WEAKENED'
    if confirmed:return 'SESSION_'+str(confirmed)+'_CONFIRMED'
    return 'TECHNICAL_WATCH'


def _sync_ai_state(c,scenario,reason,milestone_number):
    milestone=c.execute('''SELECT * FROM scenario_ai_milestones
        WHERE scenario_id=? AND reason=? AND milestone=?''',
        (scenario['scenario_id'],reason,milestone_number)).fetchone()
    if not milestone:return None
    job=c.execute('''SELECT id,state,error_type FROM large_movement_jobs
        WHERE json_extract(packet,'$.setup.scenario_id')=?
          AND json_extract(packet,'$.setup.scenario_ai_reason')=?
          AND json_extract(packet,'$.setup.scenario_ai_milestone')=?
        ORDER BY created_at DESC LIMIT 1''',
        (scenario['scenario_id'],reason,milestone_number)).fetchone()
    if job and (job['state']!=milestone['state'] or job['id']!=milestone['job_id']):
        c.execute('''UPDATE scenario_ai_milestones SET state=?,job_type='large_movement_jobs',
            job_id=?,last_error=?,updated_at=? WHERE scenario_id=? AND reason=? AND milestone=?''',
            (job['state'],job['id'],job['error_type'],datetime.now(timezone.utc).isoformat(),
             scenario['scenario_id'],reason,milestone_number))
        return job['state']
    return milestone['state']


def _closed_sessions(c,ticker,started_at,start_session,as_of):
    return c.execute('''SELECT * FROM daily_candles
        WHERE ticker=? AND session_date>=? AND closed_at<=?
        ORDER BY session_date''',(ticker,start_session,as_of)).fetchall()


def _confirm_sessions(c,scenario,as_of,now,reconstructed=False):
    inserted=[]
    for row in _closed_sessions(c,scenario['ticker'],scenario['started_at'],scenario['start_session'],as_of):
        if not _positive(row['close']) or float(row['close'])<=float(scenario['breakout_level']):continue
        observation_id=_latest_observation_id(c,scenario['ticker'],row['closed_at'])
        changed=c.execute('''INSERT OR IGNORE INTO scenario_session_confirmations(
            scenario_id,session_date,market,session_close,breakout_level,confirmed_at,
            source_observation_id,source_daily_candle_ticker,source_daily_candle_session,
            reconstructed,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (scenario['scenario_id'],row['session_date'],scenario['market'],row['close'],
             scenario['breakout_level'],row['closed_at'],observation_id,scenario['ticker'],
             row['session_date'],int(bool(reconstructed)),now)).rowcount
        if changed:
            inserted.append(row['session_date'])
            _event(c,scenario['scenario_id'],'SESSION_CONFIRMED',row['session_date'],row['closed_at'],
                   {'session_date':row['session_date'],'session_close':row['close'],
                    'breakout_level':scenario['breakout_level'],'source_observation_id':observation_id},
                   reconstructed)
    return inserted


def _start(c,snapshot,session_date,now,reconstructed=False):
    matrix=snapshot.get('price_matrix') or {};ticker=snapshot['ticker'];price=float(snapshot['price'])
    reference=matrix.get('anchor_price');change=matrix.get('change_pct')
    if not _positive(reference) or not isinstance(change,(int,float)) or change<=0:return None
    started=_iso(snapshot['acquired_at'])
    breakout=float(_breakout_level(c,ticker,session_date,price,float(reference)))
    scenario_id='scenario_'+_hash(ticker,'UP',started,reference,price)[:32]
    row=(scenario_id,ticker,'UP',_market(ticker),started,session_date,float(reference),price,
         breakout,started,float(reference),None,None,price,price,(price/float(reference)-1)*100,
         'OPEN','TECHNICAL_WATCH',None,None,ALGORITHM_VERSION,int(bool(reconstructed)),now,now)
    c.execute('''INSERT INTO market_scenarios(
        scenario_id,ticker,direction,market,started_at,start_session,initial_reference_price,
        initial_trigger_price,breakout_level,breakout_at,invalidation_level,
        first_confirmed_session,last_confirmed_session,latest_price,peak_price,cumulative_move_pct,
        lifecycle_status,phase,closed_at,close_reason,algorithm_version,reconstructed,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',row)
    _event(c,scenario_id,'SCENARIO_STARTED','start',started,
           {'ticker':ticker,'direction':'UP','initial_reference_price':reference,
            'initial_trigger_price':price,'breakout_level':breakout,'start_session':session_date},
           reconstructed)
    _event(c,scenario_id,'BREAKOUT_DETECTED','initial',started,
           {'breakout_level':breakout,'price':price},reconstructed)
    c.execute('''INSERT OR IGNORE INTO scenario_ai_milestones(
        scenario_id,reason,milestone,state,created_at,updated_at) VALUES(?,?,?,?,?,?)''',
        (scenario_id,INITIAL_AI_REASON,INITIAL_AI_MILESTONE,'DUE',now,now))
    _event(c,scenario_id,'AI_REVIEW_DUE','initial-move',started,
           {'reason':INITIAL_AI_REASON,'milestone':INITIAL_AI_MILESTONE,
            'trigger_price':price,'initial_reference_price':reference},reconstructed)
    return c.execute('SELECT * FROM market_scenarios WHERE scenario_id=?',(scenario_id,)).fetchone()


def record_snapshot(store,snapshot,threshold_pct,session_date,now=None,reconstructed=False):
    """Extend one durable UP scenario; never rewrites legacy market history."""
    ticker=str(snapshot.get('ticker') or '').strip().upper();price=snapshot.get('price')
    if not ticker or not _positive(price):return {'status':'INVALID_SNAPSHOT'}
    at=_iso(snapshot.get('acquired_at'));written=_iso(now or datetime.now(timezone.utc))
    matrix=snapshot.get('price_matrix') or {};reference=matrix.get('anchor_price')
    reference_session=matrix.get('reference_session');change=matrix.get('change_pct')
    basis=(matrix.get('price_basis') or snapshot.get('price_basis') or {})
    with store.transaction() as c:
        c.execute('''INSERT INTO scenario_daily_reference_state(
            ticker,session_date,previous_session_close,previous_close_session_date,current_price,
            daily_change_pct,price_source,current_price_at,price_basis_status,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(ticker,session_date) DO UPDATE SET
              previous_session_close=COALESCE(scenario_daily_reference_state.previous_session_close,
                  excluded.previous_session_close),
              previous_close_session_date=COALESCE(scenario_daily_reference_state.previous_close_session_date,
                  excluded.previous_close_session_date),
              current_price=excluded.current_price,daily_change_pct=excluded.daily_change_pct,
              price_source=excluded.price_source,current_price_at=excluded.current_price_at,
              price_basis_status=excluded.price_basis_status,updated_at=excluded.updated_at''',
            (ticker,session_date,reference if _positive(reference) else None,reference_session,float(price),
             change if isinstance(change,(int,float)) else None,snapshot.get('source'),at,
             str(basis.get('status') or matrix.get('reference_status') or 'UNKNOWN'),written))
        scenario=c.execute("SELECT * FROM market_scenarios WHERE ticker=? AND direction='UP' AND lifecycle_status='OPEN'",
                           (ticker,)).fetchone()
        if scenario is None:
            if not _basis_ready(matrix,snapshot):
                return {'status':'UNTRUSTED_DAILY_REFERENCE','daily_change_pct':change}
            effective_threshold=(max(float(threshold_pct),PENNY_TRIGGER_PCT)
                                 if _positive(reference) and float(reference)<penny_price_limit(
                                     ticker,snapshot.get('currency'))
                                 else float(threshold_pct))
            if not isinstance(change,(int,float)) or change<effective_threshold:
                return {'status':'NO_OPEN_SCENARIO','daily_change_pct':change}
            scenario=_start(c,snapshot,session_date,written,reconstructed)
        if scenario is None:return {'status':'NO_OPEN_SCENARIO'}
        _confirm_sessions(c,scenario,at,written,reconstructed)
        confirmations=c.execute('''SELECT session_date FROM scenario_session_confirmations
            WHERE scenario_id=? ORDER BY session_date''',(scenario['scenario_id'],)).fetchall()
        count=len(confirmations);first=confirmations[0]['session_date'] if confirmations else None
        last=confirmations[-1]['session_date'] if confirmations else None
        latest=float(price);peak=max(float(scenario['peak_price']),latest)
        cumulative=(latest/float(scenario['initial_reference_price'])-1)*100
        latest_closed=c.execute('''SELECT session_date,close,closed_at FROM daily_candles
            WHERE ticker=? AND session_date>=? AND closed_at<=?
            ORDER BY session_date DESC LIMIT 1''',(ticker,scenario['start_session'],at)).fetchone()
        if (latest_closed and float(latest_closed['close'])<float(scenario['invalidation_level'])):
            reason='INVALIDATED_BY_SESSION_CLOSE'
            c.execute('''UPDATE market_scenarios SET first_confirmed_session=?,last_confirmed_session=?,
                latest_price=?,peak_price=?,cumulative_move_pct=?,lifecycle_status='CLOSED',phase='INVALIDATED',
                closed_at=?,close_reason=?,updated_at=? WHERE scenario_id=?''',
                (first,last,latest,peak,cumulative,latest_closed['closed_at'],reason,written,scenario['scenario_id']))
            _event(c,scenario['scenario_id'],'SCENARIO_INVALIDATED',latest_closed['session_date'],
                   latest_closed['closed_at'],{'reason':reason,'session_date':latest_closed['session_date'],
                   'session_close':latest_closed['close'],'invalidation_level':scenario['invalidation_level']},
                   reconstructed)
            _event(c,scenario['scenario_id'],'SCENARIO_CLOSED',reason,latest_closed['closed_at'],
                   {'reason':reason},reconstructed)
            return {'status':'CLOSED','scenario_id':scenario['scenario_id'],'phase':'INVALIDATED',
                    'confirmed_sessions':count,'ai_due':False,'close_reason':reason,
                    'daily_change_pct':change,'cumulative_move_pct':cumulative}
        initial_state=_sync_ai_state(c,scenario,INITIAL_AI_REASON,INITIAL_AI_MILESTONE)
        review_reason=INITIAL_AI_REASON;review_milestone=INITIAL_AI_MILESTONE
        milestone_state=initial_state
        if count>=AI_MILESTONE:
            c.execute('''INSERT OR IGNORE INTO scenario_ai_milestones(
                scenario_id,reason,milestone,state,created_at,updated_at) VALUES(?,?,?,?,?,?)''',
                (scenario['scenario_id'],AI_REASON,AI_MILESTONE,'DUE',written,written))
            review_reason=AI_REASON;review_milestone=AI_MILESTONE
            milestone_state=_sync_ai_state(c,scenario,AI_REASON,AI_MILESTONE) or 'DUE'
        phase=_phase(count,milestone_state)
        c.execute('''UPDATE market_scenarios SET first_confirmed_session=?,last_confirmed_session=?,
            latest_price=?,peak_price=?,cumulative_move_pct=?,phase=?,updated_at=? WHERE scenario_id=?''',
            (first,last,latest,peak,cumulative,phase,written,scenario['scenario_id']))
        return {'status':'OPEN','scenario_id':scenario['scenario_id'],'phase':phase,
                'confirmed_sessions':count,'ai_due':milestone_state in ('DUE','FAILED'),
                'ai_reason':review_reason,'ai_milestone':review_milestone,
                'daily_change_pct':change,'cumulative_move_pct':cumulative,
                'initial_reference_price':scenario['initial_reference_price'],
                'breakout_level':scenario['breakout_level']}


def mark_ai_dispatch(store,scenario_id,state,job_id=None,error=None,now=None,
                     reason=AI_REASON,milestone=AI_MILESTONE):
    if not scenario_id:return False
    at=_iso(now or datetime.now(timezone.utc));normalized=str(state or 'DUE')
    with store.transaction() as c:
        changed=c.execute('''UPDATE scenario_ai_milestones SET state=?,job_type=?,job_id=?,last_error=?,updated_at=?
            WHERE scenario_id=? AND reason=? AND milestone=?''',
            (normalized,'large_movement_jobs' if job_id else None,job_id,error,at,
             scenario_id,reason,milestone)).rowcount
        if changed:
            event_type='AI_DEFERRED' if normalized=='DEFERRED_BUDGET' else 'AI_FAILED' if normalized=='FAILED' else 'AI_QUEUED'
            _event(c,scenario_id,event_type,'milestone:'+str(milestone)+':'+normalized,at,
                   {'reason':reason,'milestone':milestone,'state':normalized,'job_id':job_id})
    return bool(changed)


def latest_job_for_scenario(store,scenario_id,reason=None,milestone=None):
    with store.connection() as c:
        sql='''SELECT id,state,error_type FROM large_movement_jobs
            WHERE json_extract(packet,'$.setup.scenario_id')=?'''
        params=[scenario_id]
        if reason is not None:
            sql+=" AND json_extract(packet,'$.setup.scenario_ai_reason')=?";params.append(reason)
        if milestone is not None:
            sql+=" AND json_extract(packet,'$.setup.scenario_ai_milestone')=?";params.append(milestone)
        row=c.execute(sql+' ORDER BY created_at DESC LIMIT 1',params).fetchone()
        return dict(row) if row else None


def open_scenario(store,ticker,direction='UP'):
    with store.connection() as c:
        row=c.execute('''SELECT s.*,
            (SELECT count(*) FROM scenario_session_confirmations x WHERE x.scenario_id=s.scenario_id) AS confirmed_sessions
            FROM market_scenarios s WHERE ticker=? AND direction=? AND lifecycle_status='OPEN' ''',
            (ticker,direction)).fetchone()
        return dict(row) if row else None


def context(store,ticker,direction='UP'):
    """Return one public, stable contract for every consumer of a scenario.

    Daily reference fields deliberately remain separate from the immutable
    scenario reference.  Consumers must not infer the complete move from the
    legacy daily price matrix.
    """
    with store.connection() as c:
        row=c.execute('''SELECT s.*,
            (SELECT count(*) FROM scenario_session_confirmations x
             WHERE x.scenario_id=s.scenario_id) AS confirmed_sessions,
            (SELECT max(session_date) FROM scenario_session_confirmations x
             WHERE x.scenario_id=s.scenario_id) AS latest_confirmed_session
            FROM market_scenarios s
            WHERE ticker=? AND direction=? AND lifecycle_status='OPEN' ''',
            (str(ticker or '').strip().upper(),direction)).fetchone()
        if not row:return None
        saved=dict(row)
        daily=c.execute('''SELECT * FROM scenario_daily_reference_state
            WHERE ticker=? ORDER BY session_date DESC LIMIT 1''',(saved['ticker'],)).fetchone()
        milestone=c.execute('''SELECT reason,milestone,state,job_type,job_id,last_error,updated_at
            FROM scenario_ai_milestones WHERE scenario_id=?
            ORDER BY milestone DESC,updated_at DESC LIMIT 1''',(saved['scenario_id'],)).fetchone()
    result={
        'contract':'KI-MULTI-SESSION-SCENARIO-20261127-v1',
        'scenario_id':saved['scenario_id'],'ticker':saved['ticker'],
        'direction':saved['direction'],'market':saved['market'],
        'lifecycle_status':saved['lifecycle_status'],'phase':saved['phase'],
        'started_at':saved['started_at'],'start_session':saved['start_session'],
        'initial_reference_price':saved['initial_reference_price'],
        'initial_trigger_price':saved['initial_trigger_price'],
        'breakout_level':saved['breakout_level'],'breakout_at':saved['breakout_at'],
        'invalidation_level':saved['invalidation_level'],
        'latest_price':saved['latest_price'],'peak_price':saved['peak_price'],
        'cumulative_move_pct':saved['cumulative_move_pct'],
        'confirmed_sessions':saved['confirmed_sessions'],
        'first_confirmed_session':saved['first_confirmed_session'],
        'last_confirmed_session':saved['last_confirmed_session'],
        'latest_confirmed_session':saved['latest_confirmed_session'],
        'reconstructed':bool(saved['reconstructed']),
        'updated_at':saved['updated_at'],
    }
    if daily:
        result['daily']={key:daily[key] for key in (
            'session_date','previous_session_close','previous_close_session_date',
            'current_price','daily_change_pct','price_source','current_price_at',
            'price_basis_status','updated_at')}
    if milestone:
        result['ai_milestone']=dict(milestone)
    return result
