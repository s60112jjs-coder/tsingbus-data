#!/usr/bin/env python3
"""Conservative, source-verified NTHU shuttle notice updater.

Only clear official BOTH-system suspensions are automatically applied.
PDF/image timetables must not be guessed from an unverified OCR output.
"""
import datetime as dt
import hashlib
import json
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from crawl import LIST_URL, classify, fetch_detail, fetch_list

ROOT = Path(__file__).resolve().parents[1]
SPAN = re.compile(
    r'(?:(?P<year>20\d{2}|1\d{2})\s*年\s*)?'
    r'(?P<m1>\d{1,2})\s*[月/]\s*(?P<d1>\d{1,2})\s*日?\s*'
    r'(?:[（(](?P<w1>[一二三四五六日天])[）)])?\s*'
    r'(?:~|～|至|－|—|–|-)\s*'
    r'(?:(?P<m2>\d{1,2})\s*[月/])?\s*(?P<d2>\d{1,2})\s*日?\s*'
    r'(?:[（(](?P<w2>[一二三四五六日天])[）)])?'
)
WEEK = '一二三四五六日'
TIME = re.compile(r'^\d{2}:\d{2}$')


class UnsafeNotice(ValueError):
    pass


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def parse_date_span(text, today):
    matches = list(SPAN.finditer(text))
    if not matches:
        raise UnsafeNotice('公告未提供明確起迄日期')
    spans = []
    for match in matches:
        g = match.groupdict()
        first_month, first_day = int(g['m1']), int(g['d1'])
        last_month, last_day = int(g['m2'] or g['m1']), int(g['d2'])
        explicit = g['year']
        year = int(explicit) if explicit else None
        if year is not None and year < 1911:
            year += 1911
        possible = [year] if year else [today.year - 1, today.year, today.year + 1]
        candidates = []
        for y in possible:
            try:
                first = dt.date(y, first_month, first_day)
                last = dt.date(y + int((last_month, last_day) < (first_month, first_day)), last_month, last_day)
            except ValueError:
                continue
            if not (0 <= (last - first).days <= 13 and -14 <= (first - today).days <= 120):
                continue
            if g['w1'] and WEEK[first.weekday()] != g['w1'].replace('天', '日'):
                continue
            if g['w2'] and WEEK[last.weekday()] != g['w2'].replace('天', '日'):
                continue
            candidates.append((first, last))
        if len(candidates) != 1:
            raise UnsafeNotice('公告年份或星期與日期不能唯一對應')
        spans.append(candidates[0])
    if len(set(spans)) != 1:
        raise UnsafeNotice('公告中存在多個不同日期區間')
    start, end = spans[0]
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def validate_timetables(data, system):
    if data.get('system') != system or not isinstance(data.get('timetables'), list) or not data['timetables']:
        raise ValueError('Invalid timetable schema')
    periods = data['timetables']
    for i, period in enumerate(periods):
        start = dt.date.fromisoformat(period['validFrom'])
        end = dt.date.fromisoformat(period['validTo'])
        if start > end or (i and start != dt.date.fromisoformat(periods[i-1]['validTo']) + dt.timedelta(days=1)):
            raise ValueError(f'Overlapping/missing periods: {system}')
        keys = ('weekdayDepartures', 'saturdayDepartures') if system == 'CAMPUS' else ('weekdayDepartures', 'weekendDepartures')
        for key in keys:
            departures = period.get(key)
            if not isinstance(departures, list):
                raise ValueError('Missing departure list')
            for trip in departures:
                clock = trip.get('time')
                if not isinstance(clock, str) or not TIME.fullmatch(clock):
                    raise ValueError('Malformed departure time')
                hh, mm = map(int, clock.split(':'))
                if hh > 23 or mm > 59 or not trip.get('routeId') or not trip.get('departureStopId'):
                    raise ValueError('Invalid shuttle departure')
                if type(trip.get('isPaidSubstitute')) is not bool:
                    raise ValueError('Missing substitution flag')
    return dt.date.fromisoformat(periods[-1]['validTo'])


def validate_overrides(data):
    seen = set()
    for item in data.get('overrides', []):
        date = item['date']
        if dt.date.fromisoformat(date).isoformat() != date:
            raise ValueError('Invalid override date')
        key = (date, item['system'])
        if key in seen or type(item.get('suspended')) is not bool:
            raise ValueError('Duplicated or invalid override')
        if not item.get('noteZh') or not item.get('noteEn'):
            raise ValueError('Missing bilingual notes')
        seen.add(key)


def suspension_dates(title, body, today):
    combined = title + '\n' + body
    if not ('停駛' in combined or '停止行駛' in combined):
        raise UnsafeNotice('沒有明確停駛措辭')
    if not ('校園公車' in combined and '南大校區區間車' in combined):
        raise UnsafeNotice('未明確同時指定校園公車與南大區間車')
    return parse_date_span(title, today)


def apply_suspension(dates, data):
    existing = data['overrides']
    # Validate ALL target dates first: one conflicted date must block the entire notice.
    for date in dates:
        matches = [x for x in existing if x['date'] == date.isoformat()]
        if any(x['system'] != 'ALL' or x['suspended'] is not True for x in matches):
            raise UnsafeNotice(f'{date}: 既有停駛設定存在衝突')
    added = []
    for date in dates:
        if any(x['date'] == date.isoformat() for x in existing):
            continue
        item = {
            'date': date.isoformat(), 'system': 'ALL', 'suspended': True,
            'noteZh': '清華大學官方公告：校園公車及南大校區區間車停駛',
            'noteEn': 'No service (official NTHU shuttle suspension notice)'
        }
        existing.append(item)
        added.append(item)
    existing.sort(key=lambda x: (x['date'], x['system']))
    return added


def digest(item):
    return hashlib.sha256((item['title'] + item['body'] + '|'.join(item['pdfs'])).encode('utf-8')).hexdigest()[:16]


def reviewed_digest(reviewed, item_id):
    entry = (reviewed or {}).get('reviewed', {}).get(item_id)
    return entry.get('digest') if isinstance(entry, dict) else None


# A timetable notice's validity range, e.g. 115/12/28(一)~116/2/13(六), 2026.12.28 ~ 2027.02.13
# or the compact ROC form in attachment names, 1151228~1160213.
RANGE = re.compile(
    r'(?P<y1>\d{2,4})\s*[/.]\s*(?P<m1>\d{1,2})\s*[/.]\s*(?P<d1>\d{1,2})\s*(?:[（(](?P<w1>[一二三四五六日天])[）)])?'
    r'\s*(?:~|～|至|－|—|–|-)\s*'
    r'(?P<y2>\d{2,4})\s*[/.]\s*(?P<m2>\d{1,2})\s*[/.]\s*(?P<d2>\d{1,2})\s*(?:[（(](?P<w2>[一二三四五六日天])[）)])?'
)
COMPACT_RANGE = re.compile(
    r'(?<!\d)(?P<y1>1\d{2})(?P<m1>[01]\d)(?P<d1>[0-3]\d)\s*(?:~|～|－|—|–|-)\s*'
    r'(?P<y2>1\d{2})(?P<m2>[01]\d)(?P<d2>[0-3]\d)(?!\d)'
)


def _normalise(text):
    return COMPACT_RANGE.sub('<RANGE>', RANGE.sub('<RANGE>', text))


def content_digest(item):
    """Digest of a notice with its validity range blanked out.

    Two versions with the same content digest differ only in the stated start/end dates
    (or a typo in them); any other edit to the title, text or attachment names changes it.
    """
    parts = [_normalise(item['title']), _normalise(item['body'])] + [_normalise(p) for p in item['pdfs']]
    return hashlib.sha256('\x1f'.join(parts).encode('utf-8')).hexdigest()[:16]


def _year(value):
    year = int(value)
    return year + 1911 if year < 1911 else year


def _endpoint(year, month, day, weekday, alternatives):
    years = [year, year - 1, year + 1] if alternatives else [year]
    found = []
    for y in years:
        try:
            date = dt.date(y, month, day)
        except ValueError:
            continue
        if weekday and WEEK[date.weekday()] != weekday.replace('天', '日'):
            continue
        found.append(date)
    return found


def stated_ranges(item):
    """Every validity range a notice states, as (start, end) dates; UnsafeNotice if unclear."""
    ranges = set()
    texts = [item['title'], item['body']] + list(item['pdfs'])
    for text in texts:
        for pattern in (RANGE, COMPACT_RANGE):
            for m in pattern.finditer(text):
                g = m.groupdict()
                # A weekday printed next to a date settles a mistyped year (115/2/12(五) is 2027-02-12).
                starts = _endpoint(_year(g['y1']), int(g['m1']), int(g['d1']), g.get('w1'), bool(g.get('w1')))
                ends = _endpoint(_year(g['y2']), int(g['m2']), int(g['d2']), g.get('w2'), bool(g.get('w2')))
                pairs = {(a, b) for a in starts for b in ends if 0 <= (b - a).days <= 200}
                if len(pairs) != 1:
                    raise UnsafeNotice('公告的適用期間無法唯一判讀')
                ranges |= pairs
    return ranges


def _period_for(item_id, systems):
    marker = f'406-1165-{item_id},'
    for system, data in systems:
        for index, period in enumerate(data['timetables']):
            if marker in period.get('sourceNote', ''):
                return system, data, index
    return None


def _runs_on(system, period, date, overrides):
    if any(o['date'] == date.isoformat() and o['system'] in ('ALL', system) and o['suspended'] is True
           for o in overrides['overrides']):
        return False
    weekday = date.weekday()
    if weekday < 5:
        return bool(period.get('weekdayDepartures'))
    if system == 'CAMPUS':
        return weekday == 5 and bool(period.get('saturdayDepartures'))
    return bool(period.get('weekendDepartures'))


def _fmt(date):
    return f'{date.year}/{date.month}/{date.day}'


def reconcile_range(item, systems, overrides):
    """Match a reviewed timetable notice whose only edit is its stated validity range.

    Returns 'reviewed' when the stated range already equals the transcribed period, or
    'range-adjusted' after moving the period's end to the newly stated end when every day
    gained or lost is one on which that timetable runs no trips. Anything else (a changed
    start, a range that adds or drops service days, a clash with the next period, an
    unreadable range) raises UnsafeNotice so a person checks it.
    """
    found = _period_for(item['id'], systems)
    if not found:
        raise UnsafeNotice('找不到這則公告對應的已轉錄班表期間')
    system, data, index = found
    period = data['timetables'][index]
    ranges = stated_ranges(item)
    if len(ranges) != 1:
        raise UnsafeNotice('公告各處寫的適用期間不一致或未寫明')
    start, end = ranges.pop()
    old_start = dt.date.fromisoformat(period['validFrom'])
    old_end = dt.date.fromisoformat(period['validTo'])
    if (start, end) == (old_start, old_end):
        return 'reviewed'
    if start != old_start:
        raise UnsafeNotice(f'公告的生效日改為 {start}，與已轉錄的 {old_start} 不同')
    later = data['timetables'][index + 1] if index + 1 < len(data['timetables']) else None
    if later and dt.date.fromisoformat(later['validFrom']) != end + dt.timedelta(days=1):
        raise UnsafeNotice(f'公告的結束日改為 {end}，會與下一期班表的起始日衝突')
    lo, hi = min(old_end, end), max(old_end, end)
    changed = [lo + dt.timedelta(days=i) for i in range(1, (hi - lo).days + 1)]
    serviced = [d for d in changed if _runs_on(system, period, d, overrides)]
    if serviced:
        raise UnsafeNotice(f'公告的結束日改為 {end}，增減的日期中有行駛日 {serviced[0]}')
    period['validTo'] = end.isoformat()
    note = period.get('sourceNote', '')
    period['sourceNote'] = note.replace(f'{_fmt(old_start)}~{_fmt(old_end)}', f'{_fmt(start)}~{_fmt(end)}')
    return 'range-adjusted'


def process(items, state, campus, nanda, overrides, today, reviewed=None, adjusted=None):
    validate_timetables(campus, 'CAMPUS')
    validate_timetables(nanda, 'NANDA_SHUTTLE')
    validate_overrides(overrides)
    systems = (('CAMPUS', campus), ('NANDA_SHUTTLE', nanda))
    adjusted = adjusted if adjusted is not None else set()
    added, reviews, processed = [], [], []
    for item in items:
        stamp = digest(item)
        content = content_digest(item)
        previous = state.setdefault('seen', {}).get(item['id'])
        registry_digest = reviewed_digest(reviewed, item['id'])
        if previous and previous.get('digest') == stamp:
            if registry_digest == stamp:
                # Remember what the hand-checked version said, minus its dates.
                previous['reviewedContent'] = content
            continue
        title = item['title']
        if classify(title)[1] != '需更新資料':
            state['seen'][item['id']] = {'title': title, 'digest': stamp}
            continue
        known_content = (previous or {}).get('reviewedContent')
        if registry_digest == stamp:
            # A maintainer already transcribed this exact notice version by hand.
            state['seen'][item['id']] = {'title': title, 'digest': stamp, 'reviewedContent': content}
            processed.append({'id': item['id'], 'digest': stamp, 'status': 'reviewed'})
            continue
        try:
            if known_content and known_content == content:
                # Same hand-checked notice; only its stated start/end dates were edited.
                status = reconcile_range(item, systems, overrides)
                if status == 'range-adjusted':
                    adjusted.add(_period_for(item['id'], systems)[0])
                state['seen'][item['id']] = {'title': title, 'digest': stamp, 'reviewedContent': content}
                processed.append({'id': item['id'], 'digest': stamp, 'status': status})
                continue
            if '時刻表' in title:
                raise UnsafeNotice('時刻表附件可能是圖片或PDF，尚無可信的完整班次機器解析結果')
            dates = suspension_dates(title, item['body'], today)
            added.extend(apply_suspension(dates, overrides))
            status = 'handled'
        except UnsafeNotice as err:
            reviews.append({'id': item['id'], 'digest': stamp, 'title': title, 'url': item['url'], 'reason': str(err)})
            status = 'manual_review'
        entry = {'title': title, 'digest': stamp}
        if known_content:
            entry['reviewedContent'] = known_content
        state['seen'][item['id']] = entry
        processed.append({'id': item['id'], 'digest': stamp, 'status': status})
    validate_overrides(overrides)
    for system, data in systems:
        end = validate_timetables(data, system)
        if (end - today).days <= 7:
            reviews.append({'id': 'coverage-' + system, 'digest': end.isoformat(),
                            'title': system + ' 班表即將到期', 'url': LIST_URL,
                            'reason': f'最新班表僅涵蓋到 {end}，尚無可靠的後續班表'})
    return added, reviews, processed


def main():
    today = dt.datetime.now(ZoneInfo('Asia/Taipei')).date()
    campus = read_json(ROOT / 'docs/v1/campus.json')
    nanda = read_json(ROOT / 'docs/v1/nanda.json')
    overrides = read_json(ROOT / 'docs/v1/overrides.json')
    state = read_json(ROOT / 'state.json')
    reviewed_path = ROOT / 'campus-reviewed.json'
    reviewed = read_json(reviewed_path) if reviewed_path.exists() else {}
    if not state.get('seen'):
        raise SystemExit('Cannot scan with an unseeded notice state')
    items = fetch_list()
    if not items:
        raise SystemExit('Official notice list empty; no automatic changes')
    for item in items:
        body, pdfs = fetch_detail(item['url'])
        if body.startswith('(擷取內文失敗'):
            raise SystemExit('Official notice detail unavailable; no changes')
        item['body'], item['pdfs'] = body, pdfs
        time.sleep(1)
    adjusted = set()
    added, reviews, processed = process(items, state, campus, nanda, overrides, today, reviewed, adjusted)
    now = dt.datetime.now(ZoneInfo('Asia/Taipei')).isoformat(timespec='seconds')
    manifest_path = ROOT / 'docs/v1/manifest.json'
    for system, name, data in (('CAMPUS', 'campus', campus), ('NANDA_SHUTTLE', 'nanda', nanda)):
        if system in adjusted:
            (ROOT / f'docs/v1/{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            manifest = read_json(manifest_path)
            manifest['updatedAt'] = now
            manifest['files'][name]['updatedAt'] = now
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if added:
        (ROOT / 'docs/v1/overrides.json').write_text(json.dumps(overrides, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        path = ROOT / 'docs/v1/manifest.json'
        manifest = read_json(path)
        manifest['updatedAt'] = now
        manifest['files']['overrides']['updatedAt'] = now
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / 'state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (ROOT / 'campus-review.json').write_text(json.dumps({'reviews': reviews, 'processed': processed}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Announcements: {len(items)}; new suspensions: {len(added)}; manual reviews: {len(reviews)}')


if __name__ == '__main__':
    main()
