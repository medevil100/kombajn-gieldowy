import tempfile
import unittest
from pathlib import Path

import KI
import scenario_matrix
import scenario_reconstruction


class PersistentScenarioMatrixTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=KI.Store(Path(self.tmp.name)/'scenario.sqlite3')
        with self.store.transaction() as c:
            c.execute('''INSERT INTO daily_candles VALUES(
                'SZR.WA','2026-11-04',0.045,0.049,0.044,0.047,1000,
                '2026-11-04T16:30:00+00:00','TEST','{}')''')

    def tearDown(self):
        self.tmp.cleanup()

    def snapshot(self,day,at,price,reference,reference_day):
        return {
            'ticker':'SZR.WA','price':price,'currency':'PLN','source':'TEST',
            'acquired_at':f'{day}T{at}+00:00','candle_time':f'{day}T14:00:00+00:00',
            'price_matrix':{
                'anchor_price':reference,'anchor_at':f'{reference_day}T16:30:00+00:00',
                'reference_session':reference_day,'reference_status':'READY',
                'change_pct':(price/reference-1)*100,
                'price_basis':{'status':'READY'},
            },
        }

    def close(self,day,price,closed='16:30:00'):
        with self.store.transaction() as c:
            c.execute('''INSERT INTO daily_candles VALUES(?,?,?,?,?,?,?,?,?,?)''',
                ('SZR.WA',day,price*.95,price*1.03,price*.94,price,2000,
                 f'{day}T{closed}+00:00','TEST','{}'))

    def test_three_unique_closed_sessions_keep_one_scenario_and_make_ai_due(self):
        first=self.snapshot('2026-11-05','15:00:00',0.060,0.047,'2026-11-04')
        started=scenario_matrix.record_snapshot(self.store,first,2.0,'2026-11-05',first['acquired_at'])
        self.assertEqual(started['confirmed_sessions'],0)
        self.assertTrue(started['ai_due'])
        self.assertEqual(started['ai_reason'],'INITIAL_MATERIAL_MOVE')
        scenario_id=started['scenario_id']

        self.close('2026-11-05',0.061)
        one=scenario_matrix.record_snapshot(
            self.store,self.snapshot('2026-11-05','17:00:00',0.061,0.047,'2026-11-04'),
            2.0,'2026-11-05','2026-11-05T17:00:00+00:00')
        self.assertEqual(one['scenario_id'],scenario_id)
        self.assertEqual(one['confirmed_sessions'],1)

        repeated=scenario_matrix.record_snapshot(
            self.store,self.snapshot('2026-11-05','17:15:00',0.062,0.047,'2026-11-04'),
            2.0,'2026-11-05','2026-11-05T17:15:00+00:00')
        self.assertEqual(repeated['confirmed_sessions'],1)

        self.close('2026-11-06',0.070)
        two=scenario_matrix.record_snapshot(
            self.store,self.snapshot('2026-11-06','17:00:00',0.070,0.061,'2026-11-05'),
            2.0,'2026-11-06','2026-11-06T17:00:00+00:00')
        self.assertEqual(two['scenario_id'],scenario_id)
        self.assertEqual(two['confirmed_sessions'],2)
        self.assertAlmostEqual(two['initial_reference_price'],0.047)
        self.assertAlmostEqual(two['daily_change_pct'],(0.070/0.061-1)*100)
        self.assertAlmostEqual(two['cumulative_move_pct'],(0.070/0.047-1)*100)

        self.close('2026-11-09',0.080)
        three=scenario_matrix.record_snapshot(
            self.store,self.snapshot('2026-11-09','17:00:00',0.080,0.070,'2026-11-06'),
            2.0,'2026-11-09','2026-11-09T17:00:00+00:00')
        self.assertEqual(three['scenario_id'],scenario_id)
        self.assertEqual(three['confirmed_sessions'],3)
        self.assertEqual(three['phase'],'AI_DUE')
        self.assertTrue(three['ai_due'])
        with self.store.connection() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM market_scenarios').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT count(*) FROM scenario_session_confirmations').fetchone()[0],3)
            self.assertEqual(c.execute('SELECT count(*) FROM scenario_ai_milestones').fetchone()[0],2)

    def test_five_percent_penny_move_starts_immediate_ai_not_three_sessions_later(self):
        below=self.snapshot('2026-11-05','14:45:00',0.049349,0.047,'2026-11-04')
        below['price_matrix']['change_pct']=4.998
        self.assertEqual(scenario_matrix.record_snapshot(
            self.store,below,2.0,'2026-11-05',below['acquired_at'])['status'],'NO_OPEN_SCENARIO')
        trigger=self.snapshot('2026-11-05','15:00:00',0.04935,0.047,'2026-11-04')
        trigger['price_matrix']['change_pct']=5.0
        result=scenario_matrix.record_snapshot(
            self.store,trigger,2.0,'2026-11-05',trigger['acquired_at'])
        self.assertEqual(result['status'],'OPEN')
        self.assertEqual(result['confirmed_sessions'],0)
        self.assertTrue(result['ai_due'])
        self.assertEqual(result['ai_reason'],'INITIAL_MATERIAL_MOVE')
        self.assertEqual(result['ai_milestone'],0)

    def test_gpw_share_below_ten_pln_uses_five_percent_trigger(self):
        below=self.snapshot('2026-11-05','14:45:00',5.249,5.0,'2026-11-04')
        below['price_matrix']['change_pct']=4.98
        self.assertEqual(scenario_matrix.record_snapshot(
            self.store,below,2.0,'2026-11-05',below['acquired_at'])['status'],'NO_OPEN_SCENARIO')
        trigger=self.snapshot('2026-11-05','15:00:00',5.25,5.0,'2026-11-04')
        trigger['price_matrix']['change_pct']=5.0
        result=scenario_matrix.record_snapshot(
            self.store,trigger,2.0,'2026-11-05',trigger['acquired_at'])
        self.assertEqual(result['status'],'OPEN')
        self.assertTrue(result['ai_due'])
        self.assertEqual(result['ai_reason'],'INITIAL_MATERIAL_MOVE')

    def test_future_close_is_not_counted_and_daily_rebase_does_not_replace_scenario(self):
        first=self.snapshot('2026-11-05','15:00:00',0.060,0.047,'2026-11-04')
        started=scenario_matrix.record_snapshot(self.store,first,2.0,'2026-11-05',first['acquired_at'])
        self.close('2026-11-05',0.061)
        before_close=scenario_matrix.record_snapshot(
            self.store,self.snapshot('2026-11-05','16:00:00',0.061,0.047,'2026-11-04'),
            2.0,'2026-11-05','2026-11-05T16:00:00+00:00')
        self.assertEqual(before_close['confirmed_sessions'],0)
        next_day=scenario_matrix.record_snapshot(
            self.store,self.snapshot('2026-11-06','15:00:00',0.068,0.061,'2026-11-05'),
            2.0,'2026-11-06','2026-11-06T15:00:00+00:00')
        self.assertEqual(next_day['scenario_id'],started['scenario_id'])
        self.assertEqual(next_day['confirmed_sessions'],1)
        self.assertAlmostEqual(next_day['initial_reference_price'],0.047)

    def test_missing_higher_resistance_does_not_reject_growth(self):
        snap=self.snapshot('2026-11-05','15:00:00',0.060,0.047,'2026-11-04')
        result=scenario_matrix.record_snapshot(self.store,snap,2.0,'2026-11-05',snap['acquired_at'])
        self.assertEqual(result['status'],'OPEN')
        self.assertLess(result['breakout_level'],snap['price'])

    def test_untrusted_daily_reference_cannot_start_a_scenario(self):
        snap=self.snapshot('2026-11-05','15:00:00',0.060,0.047,'2026-11-04')
        snap['price_matrix']['reference_status']='CONFLICT'
        snap['price_matrix']['price_basis']={'status':'CONFLICT','blocked':True}
        result=scenario_matrix.record_snapshot(self.store,snap,2.0,'2026-11-05',snap['acquired_at'])
        self.assertEqual(result['status'],'UNTRUSTED_DAILY_REFERENCE')
        with self.store.connection() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM market_scenarios').fetchone()[0],0)

    def test_reconstruction_is_read_only_then_append_only_and_idempotent(self):
        for day,price,reference,reference_day in (
                ('2026-11-05',0.060,0.047,'2026-11-04'),
                ('2026-11-06',0.070,0.061,'2026-11-05'),
                ('2026-11-09',0.080,0.070,'2026-11-06')):
            self.close(day,price)
            snap=self.snapshot(day,'17:00:00',price,reference,reference_day)
            with self.store.transaction() as c:
                c.execute('''INSERT INTO observations(ticker,interval,candle_time,acquired_at,candle_status,payload)
                    VALUES(?,?,?,?,?,?)''',('SZR.WA','1h',snap['candle_time'],snap['acquired_at'],'CLOSED',KI.json_text(snap)))
        with self.store.connection() as c:
            before={name:c.execute('SELECT count(*) FROM '+name).fetchone()[0]
                    for name in ('observations','daily_candles','events','analysis_jobs','outbox')}
            plan=scenario_reconstruction.build_plan(c,2.0,['SZR.WA'])
            after={name:c.execute('SELECT count(*) FROM '+name).fetchone()[0]
                   for name in before}
        self.assertEqual(before,after)
        self.assertEqual(plan['summary']['legacy_updates'],0)
        self.assertEqual(plan['summary']['telegram_messages'],0)
        self.assertEqual(plan['summary']['provider_calls'],0)
        self.assertEqual(len(plan['scenarios']),1)
        self.assertEqual(plan['scenarios'][0]['confirmed_sessions'],3)
        self.assertEqual(plan['scenarios'][0]['phase'],'RECONSTRUCTED_REVIEW_DUE')

        applied=scenario_reconstruction.apply_plan(self.store,plan,'2026-11-26T20:00:00+00:00')
        again=scenario_reconstruction.apply_plan(self.store,plan,'2026-11-26T20:01:00+00:00')
        self.assertEqual(applied['scenarios_added'],1)
        self.assertEqual(applied['confirmations_added'],3)
        self.assertEqual(applied['telegram_messages'],0)
        self.assertEqual(applied['provider_calls'],0)
        self.assertEqual(again['scenarios_added'],0)
        self.assertEqual(again['confirmations_added'],0)
        with self.store.connection() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM observations').fetchone()[0],before['observations'])
            self.assertEqual(c.execute('SELECT count(*) FROM daily_candles').fetchone()[0],before['daily_candles'])
            self.assertEqual(c.execute('SELECT count(*) FROM outbox').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT count(*) FROM analysis_jobs').fetchone()[0],0)

    def test_reconstruction_uses_five_percent_threshold_for_penny_stocks(self):
        for at,price,change in (
                ('2026-11-05T14:45:00+00:00',0.049349,4.998),
                ('2026-11-05T15:00:00+00:00',0.04935,5.0)):
            snap=self.snapshot('2026-11-05',at[11:19],price,0.047,'2026-11-04')
            snap['price_matrix']['change_pct']=change
            with self.store.transaction() as c:
                c.execute('''INSERT INTO observations(ticker,interval,candle_time,acquired_at,candle_status,payload)
                    VALUES(?,?,?,?,?,?)''',('SZR.WA','1h',snap['candle_time'],at,'OPEN',KI.json_text(snap)))
        with self.store.connection() as c:plan=scenario_reconstruction.build_plan(c,2.0,['SZR.WA'])
        self.assertEqual(len(plan['scenarios']),1)
        self.assertEqual(plan['scenarios'][0]['started_at'],'2026-11-05T15:00:00+00:00')
        self.assertAlmostEqual(plan['scenarios'][0]['initial_reference_price'],0.047)

    def test_reconstruction_closes_invalidated_history_and_starts_a_later_scenario(self):
        records=(
            ('2026-11-05','15:00:00',0.060,0.047,'2026-11-04'),
            ('2026-11-06','18:00:00',0.040,0.061,'2026-11-05'),
            ('2026-11-09','15:00:00',0.050,0.040,'2026-11-06'))
        self.close('2026-11-05',0.061)
        self.close('2026-11-06',0.040)
        for day,clock,price,reference,reference_day in records:
            snap=self.snapshot(day,clock,price,reference,reference_day)
            with self.store.transaction() as c:
                c.execute('''INSERT INTO observations(ticker,interval,candle_time,acquired_at,candle_status,payload)
                    VALUES(?,?,?,?,?,?)''',('SZR.WA','1h',snap['candle_time'],snap['acquired_at'],'OPEN',KI.json_text(snap)))
        with self.store.connection() as c:plan=scenario_reconstruction.build_plan(c,2.0,['SZR.WA'])
        self.assertEqual(len(plan['scenarios']),2)
        first,second=plan['scenarios']
        self.assertEqual(first['lifecycle_status'],'CLOSED')
        self.assertEqual(first['phase'],'INVALIDATED')
        self.assertEqual(first['close_reason'],'INVALIDATED_BY_SESSION_CLOSE')
        self.assertEqual(second['lifecycle_status'],'OPEN')
        self.assertEqual(second['start_session'],'2026-11-09')

    def test_only_a_closed_session_can_invalidate_and_reason_is_preserved(self):
        first=self.snapshot('2026-11-05','15:00:00',0.060,0.047,'2026-11-04')
        started=scenario_matrix.record_snapshot(self.store,first,2.0,'2026-11-05',first['acquired_at'])
        intraday=self.snapshot('2026-11-05','15:15:00',0.040,0.047,'2026-11-04')
        still_open=scenario_matrix.record_snapshot(self.store,intraday,2.0,'2026-11-05',intraday['acquired_at'])
        self.assertEqual(still_open['status'],'OPEN')
        self.close('2026-11-05',0.040)
        after_close=self.snapshot('2026-11-05','17:00:00',0.040,0.047,'2026-11-04')
        closed=scenario_matrix.record_snapshot(self.store,after_close,2.0,'2026-11-05',after_close['acquired_at'])
        self.assertEqual(closed['status'],'CLOSED')
        self.assertEqual(closed['close_reason'],'INVALIDATED_BY_SESSION_CLOSE')
        with self.store.connection() as c:
            row=c.execute('SELECT * FROM market_scenarios WHERE scenario_id=?',(started['scenario_id'],)).fetchone()
            self.assertEqual(row['lifecycle_status'],'CLOSED')
            self.assertEqual(row['phase'],'INVALIDATED')
            self.assertEqual(row['close_reason'],'INVALIDATED_BY_SESSION_CLOSE')


if __name__=='__main__':
    unittest.main()
