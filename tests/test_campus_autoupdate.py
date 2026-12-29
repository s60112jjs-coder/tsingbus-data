"""Safety regression tests for official campus shuttle automatic updates."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from campus_autoupdate import (UnsafeNotice, apply_suspension, parse_date_span,
                               process, suspension_dates, validate_overrides)


class CampusUpdaterTests(unittest.TestCase):
    def setUp(self):
        self.today = dt.date(2026, 10, 26)

    def test_roc_dates_and_weekdays(self):
        dates = parse_date_span('115年10月24日(六)~10月26日(一)', self.today)
        self.assertEqual([d.isoformat() for d in dates],
                         ['2026-10-24', '2026-10-25', '2026-10-26'])

    def test_slash_dates(self):
        self.assertEqual(len(parse_date_span('10/24(六)~10/26(一)', self.today)), 3)

    def test_mismatched_weekday(self):
        with self.assertRaises(UnsafeNotice):
            parse_date_span('10/24(一)~10/26(六)', self.today)

    def test_multiple_ranges_blocked(self):
        with self.assertRaises(UnsafeNotice):
            parse_date_span('10/24~10/26及11/1~11/2', self.today)

    def test_overlong_range_blocked(self):
        with self.assertRaises(UnsafeNotice):
            parse_date_span('10/24~11/24', self.today)

    def test_not_both_systems(self):
        with self.assertRaises(UnsafeNotice):
            suspension_dates('10/24~10/26校園公車停駛', '', self.today)

    def test_reject_all_if_one_conflicted(self):
        o = {'overrides': [{'date': '2026-10-25', 'system': 'ALL', 'suspended': False,
                            'noteZh': 'x', 'noteEn': 'x'}]}
        with self.assertRaises(UnsafeNotice):
            apply_suspension(parse_date_span('10/24~10/26', self.today), o)
        self.assertEqual(len(o['overrides']), 1)

    def test_idempotence(self):
        o = {'overrides': []}
        days = parse_date_span('10/24~10/26', self.today)
        self.assertEqual(len(apply_suspension(days, o)), 3)
        self.assertEqual(len(apply_suspension(days, o)), 0)
        validate_overrides(o)

    def test_pdf_notice_never_guessed(self):
        period = {'validFrom': '2026-10-05', 'validTo': '2026-11-08',
                  'weekdayDepartures': [], 'saturdayDepartures': [], 'weekendDepartures': []}
        campus = {'system': 'CAMPUS', 'timetables': [period.copy()]}
        nanda = {'system': 'NANDA_SHUTTLE', 'timetables': [period.copy()]}
        notice = {'id': '99', 'title': '11/9~11/30校園公車時刻表', 'body': '請見附件',
                  'pdfs': ['table.pdf'], 'url': 'https://affairs.site.nthu.edu.tw/'}
        added, reviews, processed = process([notice], {'seen': {}}, campus, nanda,
                                            {'overrides': []}, self.today)
        self.assertFalse(added)
        self.assertEqual(processed[0]['status'], 'manual_review')
        self.assertIn('PDF', reviews[0]['reason'])

    def _shuttle_data(self):
        period = {'validFrom': '2026-10-05', 'validTo': '2026-11-08',
                  'weekdayDepartures': [], 'saturdayDepartures': [], 'weekendDepartures': []}
        return ({'system': 'CAMPUS', 'timetables': [period.copy()]},
                {'system': 'NANDA_SHUTTLE', 'timetables': [period.copy()]})

    def test_reviewed_notice_version_not_reflagged(self):
        from campus_autoupdate import digest
        campus, nanda = self._shuttle_data()
        notice = {'id': '99', 'title': '11/9~11/30校園公車時刻表', 'body': '請見附件',
                  'pdfs': ['table.pdf'], 'url': 'https://affairs.site.nthu.edu.tw/'}
        reviewed = {'reviewed': {'99': {'digest': digest(notice)}}}
        added, reviews, processed = process([notice], {'seen': {}}, campus, nanda,
                                            {'overrides': []}, self.today, reviewed)
        self.assertFalse(added)
        self.assertFalse([r for r in reviews if r['id'] == '99'])
        self.assertEqual(processed[0]['status'], 'reviewed')

    def test_edited_reviewed_notice_flagged_again(self):
        from campus_autoupdate import digest
        campus, nanda = self._shuttle_data()
        notice = {'id': '99', 'title': '11/9~11/30校園公車時刻表', 'body': '請見附件',
                  'pdfs': ['table.pdf'], 'url': 'https://affairs.site.nthu.edu.tw/'}
        reviewed = {'reviewed': {'99': {'digest': digest(notice)}}}
        changed = dict(notice, pdfs=['table-v2.pdf'])
        added, reviews, processed = process([changed], {'seen': {}}, campus, nanda,
                                            {'overrides': []}, self.today, reviewed)
        self.assertEqual(processed[0]['status'], 'manual_review')
        self.assertTrue([r for r in reviews if r['id'] == '99'])

    # Real notice versions of 2026-12 (official 總務處事務組 pages 321247 and 321252).
    SUSPENDED = ['2027-01-01', '2027-01-02', '2027-01-03'] + [f'2027-02-{d:02d}' for d in range(4, 11)]

    def _winter(self, campus_end='2027-02-12', nanda_end='2027-02-12'):
        trip = {'time': '07:50', 'routeId': 'RED', 'departureStopId': 'north_gate', 'isPaidSubstitute': False}
        prior = {'validFrom': '2026-11-09', 'validTo': '2026-12-27', 'weekdayDepartures': [dict(trip)],
                 'saturdayDepartures': [], 'weekendDepartures': []}
        campus = {'system': 'CAMPUS', 'timetables': [dict(prior), {
            'validFrom': '2026-12-28', 'validTo': campus_end, 'weekdayDepartures': [dict(trip)],
            'saturdayDepartures': [],
            'sourceNote': '（官方適用 2026/12/28~2027/2/12）來源：https://affairs.site.nthu.edu.tw/p/406-1165-321247,r1065.php?Lang=zh-tw'}]}
        nanda = {'system': 'NANDA_SHUTTLE', 'timetables': [dict(prior), {
            'validFrom': '2026-12-28', 'validTo': nanda_end, 'weekdayDepartures': [dict(trip)],
            'weekendDepartures': [],
            'sourceNote': '來源：https://affairs.site.nthu.edu.tw/p/406-1165-321252,r1065.php?Lang=zh-tw'}]}
        overrides = {'overrides': [{'date': d, 'system': 'ALL', 'suspended': True, 'noteZh': 'x', 'noteEn': 'x'}
                                   for d in self.SUSPENDED]}
        return campus, nanda, overrides

    def _notice(self, nid, title, pdf):
        body = (title + '\n寒假期間，每星期一至星期五行駛，周末及國定例假日停駛。\n'
                '※元旦1/1~1/3及農曆春節連續假期2/4~2/10停駛\n' + pdf)
        return {'id': nid, 'title': title, 'body': body, 'pdfs': [pdf],
                'url': f'https://affairs.site.nthu.edu.tw/p/406-1165-{nid},r1065.php?Lang=zh-tw'}

    def _campus(self, end_title, end_pdf):
        return self._notice('321247', f'115/12/28(一)~{end_title}寒假期間校園公車時刻表',
                            f'校園公車時刻表1151228~{end_pdf}(寒假).pdf')

    def _nanda(self, end_title, end_pdf):
        return self._notice('321252', f'115/12/28(一)~{end_title}寒假期間南大校區區間車時刻表',
                            f'區間車時刻表1151228-{end_pdf}(寒假).pdf')

    def _seen_reviewed(self, *notices):
        from campus_autoupdate import content_digest, digest
        return {'seen': {n['id']: {'title': n['title'], 'digest': digest(n),
                                   'reviewedContent': content_digest(n)} for n in notices}}

    def test_reviewed_version_learns_its_content(self):
        from campus_autoupdate import content_digest, digest
        campus, nanda, overrides = self._winter('2027-02-13', '2027-02-14')
        notice = self._campus('116/2/13(六)', '1160213')
        state = {'seen': {'321247': {'title': notice['title'], 'digest': digest(notice)}}}
        reviewed = {'reviewed': {'321247': {'digest': digest(notice)}}}
        added, reviews, processed = process([notice], state, campus, nanda, overrides, self.today, reviewed)
        self.assertEqual(state['seen']['321247']['reviewedContent'], content_digest(notice))
        self.assertFalse(processed)

    def test_title_year_typo_fix_not_reflagged(self):
        # 12/28: 115/2/12 corrected to 116/2/12, same timetable.
        campus, nanda, overrides = self._winter()
        old = self._campus('115/2/12(五)', '1160212')
        new = self._campus('116/2/12(五)', '1160212')
        state = self._seen_reviewed(old)
        added, reviews, processed = process([new], state, campus, nanda, overrides, self.today, {})
        self.assertFalse([r for r in reviews if r['id'] == '321247'])
        self.assertEqual(processed[0]['status'], 'reviewed')
        self.assertEqual(campus['timetables'][-1]['validTo'], '2027-02-12')

    def test_end_moved_onto_weekend_adjusts_both_timetables(self):
        # 12/29: campus end 2/12 -> 2/13(六), Nanda end 2/12 -> 2/14(日); no trips on those days.
        campus, nanda, overrides = self._winter()
        old_c, old_n = self._campus('116/2/12(五)', '1160212'), self._nanda('116/2/12(五)', '1160212')
        new_c, new_n = self._campus('116/2/13(六)', '1160213'), self._nanda('116/2/14(日)', '1160214')
        state = self._seen_reviewed(old_c, old_n)
        adjusted = set()
        added, reviews, processed = process([new_c, new_n], state, campus, nanda, overrides,
                                            self.today, {}, adjusted)
        self.assertFalse([r for r in reviews if r['id'] in ('321247', '321252')])
        self.assertEqual([p['status'] for p in processed], ['range-adjusted', 'range-adjusted'])
        self.assertEqual(campus['timetables'][-1]['validTo'], '2027-02-13')
        self.assertEqual(nanda['timetables'][-1]['validTo'], '2027-02-14')
        self.assertIn('2026/12/28~2027/2/13', campus['timetables'][-1]['sourceNote'])
        self.assertEqual(adjusted, {'CAMPUS', 'NANDA_SHUTTLE'})
        # The next run sees the same versions and changes nothing.
        again = process([new_c, new_n], state, campus, nanda, overrides, self.today, {})
        self.assertFalse(again[2])

    def test_already_transcribed_dates_not_reflagged(self):
        campus, nanda, overrides = self._winter('2027-02-13', '2027-02-14')
        state = self._seen_reviewed(self._campus('116/2/12(五)', '1160212'))
        added, reviews, processed = process([self._campus('116/2/13(六)', '1160213')], state,
                                            campus, nanda, overrides, self.today, {})
        self.assertEqual(processed[0]['status'], 'reviewed')

    def test_end_moved_onto_service_day_flagged(self):
        campus, nanda, overrides = self._winter()
        state = self._seen_reviewed(self._campus('116/2/12(五)', '1160212'))
        added, reviews, processed = process([self._campus('116/2/19(五)', '1160219')], state,
                                            campus, nanda, overrides, self.today, {})
        self.assertEqual(processed[0]['status'], 'manual_review')
        self.assertIn('行駛日', [r for r in reviews if r['id'] == '321247'][0]['reason'])
        self.assertEqual(campus['timetables'][-1]['validTo'], '2027-02-12')

    def test_start_moved_flagged(self):
        campus, nanda, overrides = self._winter()
        state = self._seen_reviewed(self._campus('116/2/12(五)', '1160212'))
        changed = self._notice('321247', '115/12/29(二)~116/2/12(五)寒假期間校園公車時刻表',
                               '校園公車時刻表1151229~1160212(寒假).pdf')
        added, reviews, processed = process([changed], state, campus, nanda, overrides, self.today, {})
        self.assertEqual(processed[0]['status'], 'manual_review')

    def test_dates_disagree_between_title_and_attachment_flagged(self):
        campus, nanda, overrides = self._winter()
        state = self._seen_reviewed(self._campus('116/2/12(五)', '1160212'))
        added, reviews, processed = process([self._campus('116/2/13(六)', '1160212')], state,
                                            campus, nanda, overrides, self.today, {})
        self.assertEqual(processed[0]['status'], 'manual_review')

    def test_changed_text_or_attachment_still_flagged(self):
        campus, nanda, overrides = self._winter()
        old = self._campus('116/2/12(五)', '1160212')
        state = self._seen_reviewed(old)
        text = dict(old, body=old['body'].replace('2/4~2/10', '2/4~2/11'))
        added, reviews, processed = process([text], state, campus, nanda, overrides, self.today, {})
        self.assertEqual(processed[0]['status'], 'manual_review')
        state = self._seen_reviewed(old)
        pdf = dict(old, pdfs=['校園公車時刻表1151228~1160212(寒假)更新版.pdf'])
        added, reviews, processed = process([pdf], state, campus, nanda, overrides, self.today, {})
        self.assertEqual(processed[0]['status'], 'manual_review')

    def test_flagged_version_keeps_reviewed_content(self):
        # A flagged edit must not erase what the hand-checked version said.
        from campus_autoupdate import content_digest
        campus, nanda, overrides = self._winter()
        old = self._campus('116/2/12(五)', '1160212')
        state = self._seen_reviewed(old)
        process([self._campus('116/2/19(五)', '1160219')], state, campus, nanda, overrides, self.today, {})
        self.assertEqual(state['seen']['321247']['reviewedContent'], content_digest(old))


if __name__ == '__main__':
    unittest.main()
