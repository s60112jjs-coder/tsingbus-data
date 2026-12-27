"""Long-weekend timetable versions of intercity routes. Synthetic data only."""
import copy
import datetime as dt
import importlib.util
import json
import unittest
from pathlib import Path

from test_sync_transit import m
from test_transit_central import central_fixture
from test_transit_reliability import FakeClient, args, factory, workspace

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('transit_alerts_holiday', ROOT / 'scripts/transit_alerts.py')
alerts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alerts)
CALENDAR = {'coverageStart': '2026-01-01', 'coverageEnd': '2027-12-31', 'holidays': ['2026-12-25', '2027-01-01']}
SOUTH = ('7500', '7513')
LONG_WEEKEND = [0, 0, 1, 1, 1, 1, 1]  # Wed 12/23 - Sun 12/27


def shift(value, minutes):
    return m.clock(m.minute(value) + minutes)


def raw_with(days, minutes=0, routes=SOUTH):
    raw = central_fixture()
    for rid in routes:
        for schedule in raw['THB' + rid]['schedules']:
            for trip in schedule['Timetables']:
                trip.pop('SpecialDays', None)
                trip['ServiceDay'] = dict(zip(m.DAY_KEYS, days))
                for stop in trip['StopTimes']:
                    for key in ('DepartureTime', 'ArrivalTime'):
                        if key in stop:
                            stop[key] = shift(stop[key], minutes)
    return raw


def two_way(raw, uid):
    """The shared fixture lists both branches the same way round; turn the second one into the way back."""
    for rows, key in ((raw[uid]['stops'], 'Stops'), (raw[uid]['schedules'], 'Timetables')):
        lists = [rows[1][key]] if key == 'Stops' else [t['StopTimes'] for t in rows[1][key]]
        for stops in lists:
            names = [(s['StopUID'], s['StopName']) for s in stops]
            for stop, (stop_uid, name) in zip(stops, reversed(names)):
                stop.update(StopUID=stop_uid, StopName=name)
    return raw


def ordinary(minutes=0):
    return m.build(raw_with([1] * 7, minutes), CALENDAR, '2026-12-22', origin_frequency_ready=True)


def route_of(data, rid):
    return next(r for r in data['routes'] if r['id'] == rid)


def app_times(data, rid, date):
    """What the App shows: a matching exception wins, then a listed holiday counts as SUNDAY."""
    day = 'SUN' if date in data['holidays'] else m.DAYS[dt.date.fromisoformat(date).weekday()]
    shown = []
    for direction in route_of(data, rid)['directions']:
        for trip in direction['trips']:
            hits = {e['runs'] for e in trip.get('serviceExceptions', []) if e['startDate'] <= date <= e['endDate']}
            if hits == {True} or not hits and day in trip['days']:
                shown.append((direction['id'], json.dumps(trip.get('times', trip.get('origin')), sort_keys=True)))
    return sorted(shown)


def at(date, hour=6):
    return dt.datetime.fromisoformat(f'{date}T{hour:02}:00:00+08:00')


class HolidayVersionTests(unittest.TestCase):
    def resilient(self, raw, today, previous, base=None):
        base = {} if base is None else base
        candidate, held = m.build_resilient(raw, CALENDAR, today, previous, True, holiday_base=base)
        return candidate, held, base

    def test_holiday_dates_use_the_holiday_version_and_ordinary_weeks_stay(self):
        usual, special = ordinary(), ordinary(7)
        result, held, base = self.resilient(raw_with(LONG_WEEKEND, 7), '2026-12-23', usual)
        self.assertEqual(held, {})
        for rid in SOUTH:
            for date in ('2026-12-23', '2026-12-24', '2026-12-25', '2026-12-26', '2026-12-27'):
                self.assertEqual(app_times(result, rid, date), app_times(special, rid, date), (rid, date))
                self.assertNotEqual(app_times(result, rid, date), app_times(usual, rid, date))
            for date in ('2026-12-21', '2026-12-22', '2026-12-28', '2026-12-29', '2026-12-30', '2027-01-01',
                         '2027-01-03', '2027-01-08', '2027-03-15'):
                self.assertEqual(app_times(result, rid, date), app_times(usual, rid, date), (rid, date))
            self.assertEqual(base[rid]['route'], route_of(usual, rid))
            self.assertEqual((base[rid]['startDate'], base[rid]['endDate']), ('2026-12-23', '2026-12-27'))

    def test_holiday_friday_with_its_own_trips_is_not_shown_on_other_days(self):
        raw = raw_with(LONG_WEEKEND)
        for schedule in raw['THB7500']['schedules']:
            extra = copy.deepcopy(schedule['Timetables'][0])
            extra['ServiceDay'] = dict(zip(m.DAY_KEYS, [0, 0, 0, 0, 1, 0, 0]))
            for stop in extra['StopTimes']:
                stop['DepartureTime'] = shift(stop['DepartureTime'], 90)
            schedule['Timetables'].append(extra)
        result, _, _ = self.resilient(raw, '2026-12-23', ordinary())
        counts = {d: len(app_times(result, '7500', d)) for d in
                  ('2026-12-24', '2026-12-25', '2026-12-27', '2026-12-28', '2027-01-01', '2027-01-08')}
        self.assertEqual(counts['2026-12-25'], 2 * counts['2026-12-24'])
        self.assertEqual({v for k, v in counts.items() if k != '2026-12-25'}, {counts['2026-12-24']})
        self.assertTrue(all(not e['runs'] for d in route_of(result, '7500')['directions']
                            for t in d['trips'] for e in t.get('serviceExceptions', [])))

    def test_single_leftover_trip_does_not_hide_the_long_weekend(self):
        # Official 7513 on 2026-12-23: [38, 35, 34, 33, 43, 42, 40] -> [0, 1, 33, 42, 43, 42, 41]
        raw = raw_with(LONG_WEEKEND, 7)
        usual_raw = raw_with([1] * 7)
        for data, days in ((usual_raw, [1] * 7), (raw, LONG_WEEKEND)):
            for schedule in data['THB7513']['schedules']:
                first = schedule['Timetables'][0]
                for n in range(1, 4):
                    extra = copy.deepcopy(first)
                    extra['ServiceDay'] = dict(zip(m.DAY_KEYS, days))
                    for stop in extra['StopTimes']:
                        stop['DepartureTime'] = shift(stop['DepartureTime'], 60 * n)
                    schedule['Timetables'].append(extra)
                if schedule['SubRouteUID'] == 'THB7513B1':
                    first['ServiceDay'] = dict(zip(m.DAY_KEYS, [0, 1, 1, 1, 1, 1, 1]))
        usual = m.build(usual_raw, CALENDAR, '2026-12-22', origin_frequency_ready=True)
        special = m.build(raw, CALENDAR, '2026-12-22', origin_frequency_ready=True)
        self.assertEqual([m.day_counts(route_of(special, '7513'))[d] for d in ('MON', 'TUE')], [0, 1])
        result, held, base = self.resilient(raw, '2026-12-23', usual)
        self.assertEqual(held, {})
        self.assertEqual(base['7513']['startDate'], '2026-12-23')
        self.assertEqual(app_times(result, '7513', '2026-12-25'), app_times(special, '7513', '2026-12-25'))
        for date in ('2026-12-21', '2026-12-22', '2026-12-28', '2026-12-29', '2027-01-01'):
            self.assertEqual(app_times(result, '7513', date), app_times(usual, '7513', date))

    def test_repeated_syncs_are_stable_and_never_lose_the_ordinary_week(self):
        usual = ordinary()
        first, _, base = self.resilient(raw_with(LONG_WEEKEND, 7), '2026-12-23', usual)
        result = first
        for today in ('2026-12-23', '2026-12-25', '2026-12-27'):
            result, held, base = self.resilient(raw_with(LONG_WEEKEND, 7), today, result, base)
            self.assertEqual(held, {})
            self.assertEqual(m.semantic(result), m.semantic(first))
        # A new ordinary timetable replaces both the old week and the overlay.
        result, held, base = self.resilient(raw_with([1] * 7, 20), '2026-12-28', result, base)
        self.assertEqual((held, base), ({}, {}))
        self.assertEqual(route_of(result, '7513'), route_of(ordinary(20), '7513'))
        # The next long weekend starts from the new ordinary week.
        result, held, base = self.resilient(raw_with(LONG_WEEKEND, 3), '2026-12-30', result, base)
        self.assertEqual(held, {})
        self.assertEqual(app_times(result, '7513', '2027-01-04'), app_times(ordinary(20), '7513', '2027-01-04'))
        self.assertEqual(app_times(result, '7513', '2027-01-01'), app_times(ordinary(3), '7513', '2027-01-01'))

    def test_lingering_holiday_version_returns_to_the_ordinary_week(self):
        usual = ordinary()
        result, _, base = self.resilient(raw_with(LONG_WEEKEND, 7), '2026-12-23', usual)
        result, held, base = self.resilient(raw_with(LONG_WEEKEND, 7), '2026-12-28', result, base)
        self.assertEqual(held, dict.fromkeys(SOUTH, 'SERVICE_DAY_LOST'))
        for rid in SOUTH:
            self.assertEqual(route_of(result, rid), route_of(usual, rid))

    def test_missing_route_during_the_long_weekend_keeps_holiday_dates(self):
        first, _, base = self.resilient(raw_with(LONG_WEEKEND, 7), '2026-12-23', ordinary())
        raw = raw_with(LONG_WEEKEND, 7)
        del raw['THB7513']
        result, held, base = self.resilient(raw, '2026-12-24', first, base)
        self.assertEqual(held, {'7513': 'SOURCE_MISSING'})
        self.assertEqual(route_of(result, '7513'), route_of(first, '7513'))
        self.assertIn('7513', base)

    def test_everything_else_that_loses_a_weekday_is_still_held(self):
        usual = ordinary()
        one_direction = raw_with(LONG_WEEKEND)
        for schedule in one_direction['THB7500']['schedules']:
            if schedule['Direction'] == 0:
                for trip in schedule['Timetables']:
                    trip['ServiceDay'] = dict(zip(m.DAY_KEYS, [0, 0, 1, 1, 0, 1, 1]))
        cases = {
            'no holiday nearby': (raw_with(LONG_WEEKEND), '2026-12-16'),
            'today is not served': (raw_with(LONG_WEEKEND), '2026-12-22'),
            'gap inside the week': (raw_with([0, 1, 0, 1, 1, 1, 1]), '2026-12-25'),
            'one direction stops on the holiday': (one_direction, '2026-12-23'),
        }
        for name, (raw, today) in cases.items():
            with self.subTest(name):
                result, held, base = self.resilient(raw, today, usual)
                self.assertEqual(held.get('7500'), 'SERVICE_DAY_LOST')
                self.assertEqual(route_of(result, '7500'), route_of(usual, '7500'))
                self.assertNotIn('7500', base)

    def raw_1728(self, trips):
        """1728 with explicit (weekday flags, clock) trips from both ends."""
        raw = two_way(raw_with([1] * 7), 'THB1728')
        for schedule in raw['THB1728']['schedules']:
            first = schedule['Timetables'][0]
            start = m.minute(first['StopTimes'][0]['DepartureTime'])
            schedule['Timetables'] = []
            for days, clock in trips:
                trip = copy.deepcopy(first)
                trip.pop('SpecialDays', None)
                trip['ServiceDay'] = dict(zip(m.DAY_KEYS, days))
                for stop in trip['StopTimes']:
                    for key in ('DepartureTime', 'ArrivalTime'):
                        if key in stop:
                            stop[key] = shift(stop[key], m.minute(clock) - start)
                schedule['Timetables'].append(trip)
        return raw

    def test_1728_long_weekend_matches_the_official_dates(self):
        # Official 1728 on 2026-12-25: [46, 46, 46, 46, 50, 34, 40] -> [0, 0, 0, 50, 34, 34, 40].
        # Thursday runs the Friday trips and the holiday Friday runs the Saturday ones, not the Sunday ones.
        weekday, friday, saturday, sunday = ('05:30', '16:40', '18:50'), ('05:30', '16:20', '18:30'), \
            ('06:00', '07:00'), ('06:00', '07:30', '14:40')

        def version(week):
            return self.raw_1728([([int(n == i) for n in range(7)], clock)
                                  for i, clocks in enumerate(week) for clock in clocks])

        usual_raw = version([weekday] * 4 + [friday, saturday, sunday])
        special_raw = version([(), (), (), friday, saturday, saturday, sunday])
        usual = m.build(usual_raw, CALENDAR, '2026-12-24', origin_frequency_ready=True)
        result, held, base = self.resilient(special_raw, '2026-12-25', usual)
        self.assertEqual(held, {})
        self.assertEqual((base['1728']['startDate'], base['1728']['endDate']), ('2026-12-24', '2026-12-27'))
        # 2026-12-18, 19 and 20 are an ordinary Friday, Saturday and Sunday.
        for date, like in (('2026-12-24', '2026-12-18'), ('2026-12-25', '2026-12-19'),
                           ('2026-12-26', '2026-12-19'), ('2026-12-27', '2026-12-20')):
            self.assertTrue(app_times(usual, '1728', like))
            self.assertEqual(app_times(result, '1728', date), app_times(usual, '1728', like), date)
        for date in ('2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-04', '2027-01-08', '2027-01-10'):
            self.assertEqual(app_times(result, '1728', date), app_times(usual, '1728', date), date)
        # The ordinary version returns on 12/28; the New Year one starts on 12/31.
        result, held, base = self.resilient(usual_raw, '2026-12-28', result, base)
        self.assertEqual((held, base), ({}, {}))
        self.assertEqual(route_of(result, '1728'), route_of(usual, '1728'))
        result, held, base = self.resilient(special_raw, '2026-12-31', result, base)
        self.assertEqual(held, {})
        self.assertEqual((base['1728']['startDate'], base['1728']['endDate']), ('2026-12-31', '2027-01-03'))
        self.assertEqual(app_times(result, '1728', '2027-01-01'), app_times(usual, '1728', '2026-12-19'))
        # Still missing weekdays after the long weekend: a real cut, held as before.
        _, held, _ = self.resilient(special_raw, '2027-01-04', result, base)
        self.assertEqual(held, {'1728': 'SERVICE_DAY_LOST'})

    def test_every_intercity_stop_time_route_accepts_a_long_weekend(self):
        for rid in ('1728', '1822', '1866', '5608', '9010'):
            with self.subTest(rid):
                raw = raw_with([1] * 7)
                if rid in m.ROUTES:
                    two_way(raw, 'THB' + rid)
                usual = m.build(raw, CALENDAR, '2026-12-22', origin_frequency_ready=True)
                for schedule in raw['THB' + rid]['schedules']:
                    for trip in schedule['Timetables']:
                        trip['ServiceDay'] = dict(zip(m.DAY_KEYS, LONG_WEEKEND))
                result, held, base = self.resilient(raw, '2026-12-23', usual)
                self.assertEqual((held, set(base)), ({}, {rid}))
                self.assertEqual(app_times(result, rid, '2026-12-29'), app_times(usual, rid, '2026-12-29'))
                _, held, _ = self.resilient(raw, '2026-12-16', usual)
                self.assertEqual(held, {rid: 'SERVICE_DAY_LOST'})

    def test_three_routes_leaving_the_long_weekend_together_do_not_block_the_sync(self):
        # 2026-12-28 00:35: 1728, 7500 and 7513 were all still served with the version that ended on 12/27.
        three = ('1728', *SOUTH)

        def data(days, minutes=0):
            return two_way(raw_with(days, minutes, three), 'THB1728')

        def fixture(days, minutes=0):
            return m.build(data(days, minutes), CALENDAR, '2026-12-22', origin_frequency_ready=True)

        usual = fixture([1] * 7)
        during, held, base = self.resilient(data(LONG_WEEKEND, 7), '2026-12-23', usual)
        self.assertEqual((held, set(base)), ({}, set(three)))
        for today in ('2026-12-28', '2026-12-29'):
            result, held, kept = self.resilient(data(LONG_WEEKEND, 7), today, during, copy.deepcopy(base))
            self.assertEqual(held, dict.fromkeys(three, 'SERVICE_DAY_LOST'))
            self.assertEqual(kept, base)
            for rid in three:
                self.assertEqual(route_of(result, rid), route_of(usual, rid))
        # The lagging routes leave the limit for unrelated trouble untouched.
        missing = data(LONG_WEEKEND, 7)
        del missing['HSZ0182']
        _, held, _ = self.resilient(missing, '2026-12-28', during, copy.deepcopy(base))
        self.assertEqual(held.pop('182'), 'SOURCE_MISSING')
        self.assertEqual(set(held), set(three))
        # Too late, other dates, or no long weekend on record: still an abnormal source, rejected as a whole.
        cases = {
            'after the grace days': (data(LONG_WEEKEND, 7), '2026-12-30', base, ['2026-12-25']),
            'different weekdays': (data([0, 0, 0, 1, 1, 1, 1], 7), '2026-12-28', base, CALENDAR['holidays']),
            'nothing on record': (data(LONG_WEEKEND, 7), '2026-12-28', {}, CALENDAR['holidays']),
        }
        for name, (raw, today, state, holidays) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(m.SourceIncomplete, 'Too many routes held at once'):
                m.build_resilient(raw, dict(CALENDAR, holidays=holidays), today, during if state else usual, True,
                                  holiday_base=copy.deepcopy(state))

    def test_city_routes_are_still_held(self):
        raw = raw_with([1] * 7)
        for schedule in raw['HSZ0182']['schedules']:
            for trip in schedule['Timetables']:
                trip['ServiceDay'] = dict(zip(m.DAY_KEYS, LONG_WEEKEND))
        _, held, base = self.resilient(raw, '2026-12-23', ordinary())
        self.assertEqual((held, base), ({'182': 'SERVICE_DAY_LOST'}, {}))

    def test_full_run_saves_the_base_clears_the_status_and_can_be_reapplied(self):
        directory, root = workspace(ordinary())
        with directory:
            (root / 'scripts/transit-holidays.json').write_text(json.dumps(CALENDAR))
            stale = m.next_status(m.empty_status(), dict.fromkeys(SOUTH, 'SERVICE_DAY_LOST'), {},
                                  '2026-12-23T09:33:19+08:00', '2026-12-22T03:18:25+08:00')
            (root / m.STATUS_PATH).write_text(json.dumps(stale))
            saved = root / 'candidate.json'
            before = {p: p.read_bytes() for p in root.rglob('*.json')}

            def sync(raw, now, **extra):
                return m.run(args(root, **extra), now, client_factory=factory(FakeClient(raw)), sleep=lambda s: None)

            result = sync(raw_with(LONG_WEEKEND, 7), at('2026-12-23'), save_candidate=saved)
            self.assertEqual((result['category'], result['held']), ('OK_CHANGED', {}))
            self.assertEqual(json.loads((root / m.STATUS_PATH).read_text())['routes'], {})
            state = json.loads((root / m.HOLIDAY_BASE_PATH).read_text())['routes']
            self.assertEqual(state['7513']['dataAsOf'], '2026-12-22T03:18:25+08:00')
            after = {p.name: p.read_bytes() for p in root.rglob('*.json')}
            self.assertEqual(sync(raw_with(LONG_WEEKEND, 7), at('2026-12-24'))['category'], 'OK_UNCHANGED')

            # Git conflict path: same result from a fresh checkout.
            for path in list(root.rglob('*.json')):
                if path != saved:
                    path.unlink()
            for path, content in before.items():
                path.write_bytes(content)
            m.run(args(root, apply_candidate=saved), at('2026-12-23'))
            self.assertEqual({p.name: p.read_bytes() for p in root.rglob('*.json')}, after)

            # Official data lags after the weekend: ordinary week at once, no alarm until it persists.
            sync(raw_with(LONG_WEEKEND, 7), at('2026-12-28'))
            status = json.loads((root / m.STATUS_PATH).read_text())
            self.assertTrue(status['routes']['7500']['diagnosis']['holidayVersionEnded'])
            self.assertEqual(status['routes']['7500']['dataAsOf'], '2026-12-22T03:18:25+08:00')

            class Episodes:
                opened = []

                def open(self, key, title, body, **_):
                    self.opened.append(title)

                def close_unless(self, prefix, keep):
                    pass

            alerts.maintain_status(Episodes(), status, None, at('2026-12-28', 7))
            self.assertFalse([t for t in Episodes.opened if '7500' in t])
            alerts.maintain_status(Episodes(), status, None, at('2026-12-28', 18))
            self.assertTrue([t for t in Episodes.opened if '7500' in t])

            sync(raw_with([1] * 7, 20), at('2026-12-29'))
            self.assertEqual(json.loads((root / m.STATUS_PATH).read_text())['routes'], {})
            self.assertEqual(json.loads((root / m.HOLIDAY_BASE_PATH).read_text())['routes'], {})


if __name__ == '__main__':
    unittest.main()
