"""Local encrypted settings, persistent memory, Open-Meteo weather, Google Calendar iCal, and opt-in PC reader."""
import base64, contextlib, datetime, io, ipaddress, json, os, re, socket, sqlite3, threading, time
from pathlib import Path
from urllib.parse import quote, urlsplit
import requests, win32crypt

DATA = Path(os.environ['LOCALAPPDATA']) / 'Jibo Reborn'
LOCK = threading.RLock()

DEFAULT_SETTINGS = {
    'owner_name': 'Domenick',
    'location': '',
    'lat': None,
    'lon': None,
    'resolved_place': '',
    'ical_url': '',
    'pc_read_enabled': False,
    'ssh_password': '',
}

WEATHER_QUERY = re.compile(
    r'\b(?:weather|temperature|temp outside|how (?:hot|cold|warm|chilly|humid|windy)|'
    r'is it (?:warm|cold|hot|chilly|raining|rainy|snowing|sunny|cloudy|humid|windy)|'
    r'will it (?:rain|snow|storm|be warm|be cold|be hot|be sunny)|'
    r'forecast|need (?:an? )?(?:umbrella|jacket|coat|sweater)|'
    r'high and low|degrees? outside|what(?: s| is) it like outside)\b',
    re.I,
)

CALENDAR_QUERY = re.compile(
    r'\b(?:calendar|schedule|on my agenda|agenda|next meeting|any meetings|meetings? (?:today|tomorrow|this week)|'
    r'appointments?|what do i have (?:today|tomorrow|this week|on)|what(?: s| is) on my (?:plate|calendar|schedule)|'
    r'my plans (?:today|tomorrow|for today|for tomorrow|this week)|am i (?:free|busy)|'
    r'events? (?:today|tomorrow|this week))\b',
    re.I,
)

CLIPBOARD_QUERY = re.compile(
    r'\b(?:read (?:my |the )?clipboard|what(?: s| is) (?:on|in) (?:my |the )?clipboard|'
    r'what did i (?:just )?copy|summarize (?:what i copied|my clipboard)|'
    r'explain what i (?:just )?copied|look at my clipboard)\b',
    re.I,
)

PC_SCREEN_QUERY = re.compile(
    r'\b(?:what(?: s| is) on my (?:computer |pc |desktop |monitor )?screen|'
    r'read my (?:computer |pc |desktop |monitor )?screen|'
    r'look at my (?:computer |pc |desktop |monitor )?screen|'
    r'what am i looking at on my (?:computer|pc|monitor|screen)|'
    r'can you see my (?:computer|pc|monitor) screen)\b',
    re.I,
)

_MEMORY_PATTERNS = (
    re.compile(r'^(?:hey jibo[, ]*)?(?:please )?(?:remember|don\'?t forget|keep in mind)(?: that)?\s+(.+)$', re.I),
    re.compile(r'^(?:hey jibo[, ]*)?(my favorite [a-z0-9 _-]{2,35} is .+)$', re.I),
)

WMO_CODES = {
    0: 'clear sky', 1: 'mainly clear', 2: 'partly cloudy', 3: 'overcast',
    45: 'foggy', 48: 'depositing rime fog',
    51: 'light drizzle', 53: 'moderate drizzle', 55: 'dense drizzle',
    56: 'light freezing drizzle', 57: 'dense freezing drizzle',
    61: 'slight rain', 63: 'moderate rain', 65: 'heavy rain',
    66: 'light freezing rain', 67: 'heavy freezing rain',
    71: 'slight snow', 73: 'moderate snow', 75: 'heavy snow', 77: 'snow grains',
    80: 'slight rain showers', 81: 'moderate rain showers', 82: 'violent rain showers',
    85: 'slight snow showers', 86: 'heavy snow showers',
    95: 'thunderstorm', 96: 'thunderstorm with slight hail', 99: 'thunderstorm with heavy hail',
}

US_STATES = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas', 'CA': 'California',
    'CO': 'Colorado', 'CT': 'Connecticut', 'DE': 'Delaware', 'FL': 'Florida', 'GA': 'Georgia',
    'HI': 'Hawaii', 'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa',
    'KS': 'Kansas', 'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland',
    'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi', 'MO': 'Missouri',
    'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada', 'NH': 'New Hampshire', 'NJ': 'New Jersey',
    'NM': 'New Mexico', 'NY': 'New York', 'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio',
    'OK': 'Oklahoma', 'OR': 'Oregon', 'PA': 'Pennsylvania', 'RI': 'Rhode Island', 'SC': 'South Carolina',
    'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas', 'UT': 'Utah', 'VT': 'Vermont',
    'VA': 'Virginia', 'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming',
    'DC': 'District of Columbia',
}

_WEATHER_CACHE = {'key': None, 'stamp': 0.0, 'value': None}
_CALENDAR_CACHE = {'url': None, 'stamp': 0.0, 'text': None}
_BEACON_CACHE = {'stamp': 0.0, 'location': ''}


def _settings_path():
    return DATA / 'settings.dpapi'


def _memories_db_path():
    return DATA / 'memories.sqlite'


def _http():
    s = requests.Session()
    s.trust_env = False
    return s


def _encrypt(obj, desc='Jibo Reborn'):
    return win32crypt.CryptProtectData(json.dumps(obj).encode('utf-8'), desc, None, None, None, 1)


def _decrypt(blob):
    return json.loads(win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1].decode('utf-8'))


def load_settings():
    with LOCK:
        out = dict(DEFAULT_SETTINGS)
        p = _settings_path()
        if p.exists():
            try:
                loaded = _decrypt(p.read_bytes())
                if isinstance(loaded, dict):
                    out.update({k: loaded[k] for k in DEFAULT_SETTINGS if k in loaded})
            except Exception:
                pass
        return out


def save_settings(updates):
    with LOCK:
        cur = load_settings()
        old_loc = (cur.get('location') or '').strip()
        cur.update({k: v for k, v in updates.items() if k in DEFAULT_SETTINGS})
        new_loc = (cur.get('location') or '').strip()
        if new_loc != old_loc and 'lat' not in updates:
            cur['lat'] = None
            cur['lon'] = None
            cur['resolved_place'] = ''
            _WEATHER_CACHE.update(key=None, stamp=0.0, value=None)
        if 'ical_url' in updates:
            _CALENDAR_CACHE.update(url=None, stamp=0.0, text=None)
        DATA.mkdir(parents=True, exist_ok=True)
        _settings_path().write_bytes(_encrypt(cur, 'Jibo settings'))
        return cur


# ---------------- Persistent Personal Memory ----------------

@contextlib.contextmanager
def _memory_db():
    DATA.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(_memories_db_path(), timeout=3)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY AUTOINCREMENT, stamp REAL, value BLOB)')
        yield db


def list_memories(limit=50):
    with LOCK, _memory_db() as db:
        rows = db.execute('SELECT id, stamp, value FROM memories ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
    items = []
    for mid, stamp, blob in rows:
        try:
            payload = _decrypt(blob)
            items.append({
                'id': mid,
                'stamp': stamp,
                'fact': payload.get('fact', ''),
                'source': payload.get('source', 'voice'),
            })
        except Exception:
            pass
    return items


def add_memory(fact, source='voice'):
    cleaned = ' '.join(str(fact or '').strip().split()).rstrip('.')
    if len(cleaned) < 3:
        return None
    cleaned = cleaned[:240]
    norm_key = cleaned.lower()
    with LOCK:
        existing = list_memories(limit=100)
        for item in existing:
            if item['fact'].lower() == norm_key:
                return item
        blob = _encrypt({'fact': cleaned, 'source': source}, 'Jibo memory')
        stamp = time.time()
        with _memory_db() as db:
            cur = db.execute('INSERT INTO memories(stamp, value) VALUES (?, ?)', (stamp, blob))
            mid = cur.lastrowid
            # Cap table at 100 entries
            db.execute('DELETE FROM memories WHERE id NOT IN (SELECT id FROM memories ORDER BY id DESC LIMIT 100)')
        return {'id': mid, 'stamp': stamp, 'fact': cleaned, 'source': source}


def delete_memory(mem_id):
    with LOCK, _memory_db() as db:
        db.execute('DELETE FROM memories WHERE id = ?', (int(mem_id),))


def clear_memories():
    with LOCK, _memory_db() as db:
        db.execute('DELETE FROM memories')


def extract_memory_from_utterance(text):
    s = ' '.join(str(text or '').strip().split())
    if not s or '?' in s:
        return None
    if re.match(r'^(?:do|did|can|could|will|would) you remember\b', s, re.I):
        return None
    for pat in _MEMORY_PATTERNS:
        m = pat.match(s)
        if m:
            fact = m.group(1).strip(' .,!').strip()
            # Normalize first-person pronouns lightly for clarity
            if len(fact) >= 4:
                return fact[:240]
    return None


def memory_prompt_snippet():
    cfg = load_settings()
    owner = (cfg.get('owner_name') or 'Domenick').strip()
    mems = list_memories(limit=15)
    parts = [f'You are chatting with {owner}.']
    if mems:
        facts = '; '.join(m['fact'] for m in reversed(mems))
        parts.append(f'Personal notes saved about {owner}: {facts}. Use them naturally only when relevant.')
    return ' '.join(parts)


# ---------------- BEacon Sync ----------------

def pull_beacon_location(robot_ip):
    if not robot_ip:
        return ''
    now = time.monotonic()
    if now - _BEACON_CACHE['stamp'] < 180 and _BEACON_CACHE['location']:
        return _BEACON_CACHE['location']
    try:
        with _http() as s:
            r = s.get(f'http://{robot_ip}:8123/api/people', timeout=2.5)
            r.raise_for_status()
            data = r.json()
        owner_acct = data.get('owner')
        members = [m for m in (data.get('members') or []) if not m.get('isJibo')]
        target = next((m for m in members if m.get('accountId') == owner_acct), members[0] if members else None)
        addr = ((target or {}).get('homeAddress') or '').strip()
        _BEACON_CACHE.update(stamp=now, location=addr)
        return addr
    except Exception:
        return ''


def sync_to_beacon(robot_ip, location='', ical_url=''):
    results = []
    with _http() as s:
        r = s.get(f'http://{robot_ip}:8123/api/people', timeout=3.5)
        r.raise_for_status()
        data = r.json()
        owner_acct = data.get('owner')
        members = [m for m in (data.get('members') or []) if not m.get('isJibo')]
        target = next((m for m in members if m.get('accountId') == owner_acct), members[0] if members else None)
        if not target:
            raise RuntimeError('No Loop owner profile found on BEacon')
        mid = target['id']
        loc = (location or '').strip()
        if loc:
            rh = s.put(f'http://{robot_ip}:8123/api/people/home', json={'id': mid, 'address': loc}, timeout=5)
            rh.raise_for_status()
            _BEACON_CACHE.update(stamp=time.monotonic(), location=loc)
            results.append('BEacon home set')
        cal = (ical_url or '').strip()
        if cal:
            if not is_safe_https_url(cal):
                raise ValueError('Calendar link must be an https:// iCal URL')
            rc = s.put(f'http://{robot_ip}:8123/api/people/calendar',
                       json={'id': mid, 'isEnabled': True, 'icalUrl': cal}, timeout=6)
            rc.raise_for_status()
            results.append('BEacon calendar synced')
    return ', '.join(results) if results else 'Nothing to sync to BEacon'


# ---------------- Live Weather (Open-Meteo) ----------------

def geocode_location(location_str):
    raw = ' '.join(str(location_str or '').strip().split())
    if not raw:
        raise ValueError('Empty location')
    with _http() as s:
        m_zip = re.match(r'^(\d{5})(?:-\d{4})?$', raw)
        if m_zip:
            z = m_zip.group(1)
            try:
                rz = s.get(f'https://api.zippopotam.us/us/{z}', timeout=4)
                if rz.status_code == 200:
                    pdata = rz.json()['places'][0]
                    lat = float(pdata['latitude'])
                    lon = float(pdata['longitude'])
                    place = f"{pdata['place name']}, {pdata['state abbreviation']}"
                    return lat, lon, place
            except Exception:
                pass
        parts = [p.strip() for p in raw.split(',') if p.strip()]
        city_query = parts[0]
        state_hint = parts[1].upper() if len(parts) > 1 else ''
        state_full = US_STATES.get(state_hint, state_hint).lower()
        rg = s.get(
            f'https://geocoding-api.open-meteo.com/v1/search?name={quote(city_query)}&count=8&language=en&format=json',
            timeout=4.5,
        )
        rg.raise_for_status()
        candidates = rg.json().get('results') or []
        if not candidates:
            raise ValueError(f'Could not locate "{raw}"')
        chosen = candidates[0]
        if state_full:
            for c in candidates:
                adm = (c.get('admin1') or '').lower()
                cc = (c.get('country_code') or '').upper()
                if state_full in adm or (state_hint in US_STATES and cc == 'US' and adm == state_full):
                    chosen = c
                    break
        lat = float(chosen['latitude'])
        lon = float(chosen['longitude'])
        adm = chosen.get('admin1') or chosen.get('country') or ''
        place = f"{chosen['name']}, {adm}".strip(', ')
        return lat, lon, place


def fetch_weather_context(robot_ip=None):
    cfg = load_settings()
    loc = (cfg.get('location') or '').strip()
    lat, lon, place = cfg.get('lat'), cfg.get('lon'), cfg.get('resolved_place') or ''
    if not loc and robot_ip:
        beacon_loc = pull_beacon_location(robot_ip)
        if beacon_loc:
            loc = beacon_loc
    if not loc and (lat is None or lon is None):
        return (
            None,
            'Weather location unset',
            'LIVE WEATHER: Home location is not configured yet. Tell the user gently to click "Setup & Memory" in the Jibo Reborn Dashboard to set their city or ZIP code. Never guess or invent temperatures.',
        )
    try:
        if lat is None or lon is None or not place:
            lat, lon, place = geocode_location(loc)
            if (cfg.get('location') or '').strip():
                save_settings({'lat': lat, 'lon': lon, 'resolved_place': place})
        cache_key = (round(lat, 3), round(lon, 3))
        now = time.monotonic()
        if _WEATHER_CACHE['key'] == cache_key and now - _WEATHER_CACHE['stamp'] < 300 and _WEATHER_CACHE['value']:
            data = _WEATHER_CACHE['value']
        else:
            url = (
                f'https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}'
                '&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m'
                '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max'
                '&temperature_unit=fahrenheit&wind_speed_unit=mph&timezone=auto&forecast_days=3'
            )
            with _http() as s:
                r = s.get(url, timeout=5)
                r.raise_for_status()
                data = r.json()
            _WEATHER_CACHE.update(key=cache_key, stamp=now, value=data)
        cur = data['current']
        daily = data['daily']
        temp = round(cur['temperature_2m'])
        feels = round(cur['apparent_temperature'])
        cond = WMO_CODES.get(cur.get('weather_code'), 'fair')
        wind = round(cur.get('wind_speed_10m', 0))
        hum = round(cur.get('relative_humidity_2m', 0))
        hi0 = round(daily['temperature_2m_max'][0])
        lo0 = round(daily['temperature_2m_min'][0])
        rain0 = daily.get('precipitation_probability_max', [0])[0] or 0
        days_summary = []
        for idx in range(min(3, len(daily.get('time', [])))):
            d_label = 'Today' if idx == 0 else ('Tomorrow' if idx == 1 else daily['time'][idx])
            d_cond = WMO_CODES.get(daily['weather_code'][idx], 'fair')
            d_hi = round(daily['temperature_2m_max'][idx])
            d_lo = round(daily['temperature_2m_min'][idx])
            d_pop = (daily.get('precipitation_probability_max') or [0] * 3)[idx] or 0
            days_summary.append(f'{d_label}: {d_cond}, high {d_hi}°F / low {d_lo}°F ({d_pop}% precip)')
        summary = f"{place}: {temp}°F ({cond}, feels like {feels}°F), high {hi0}°F / low {lo0}°F, humidity {hum}%, wind {wind} mph."
        short_note = f'Live weather · {place}: {temp}°F ({cond})'
        prompt_block = (
            f'LIVE WEATHER DATA for {place} (use ONLY these exact numbers, do not invent anything): '
            f'Right now it is {temp}°F with {cond} (feels like {feels}°F, humidity {hum}%, wind {wind} mph, rain chance today {rain0}%). '
            f'Forecast: {"; ".join(days_summary)}.'
        )
        return summary, short_note, prompt_block
    except Exception as e:
        return (
            None,
            f'Weather lookup failed ({type(e).__name__})',
            'LIVE WEATHER: Weather lookup temporarily failed. Tell the user you could not reach the weather service right now and do not guess the temperature.',
        )


# ---------------- Google Calendar (.ics) Reader ----------------

def is_safe_https_url(url):
    try:
        parts = urlsplit(str(url or '').strip())
        if parts.scheme != 'https' or not parts.hostname:
            return False
        host = parts.hostname.lower()
        if host in ('localhost', '127.0.0.1', '0.0.0.0', '::1') or host.startswith('192.168.') or host.startswith('10.'):
            return False
        return True
    except Exception:
        return False


def _unfold_ics(ics_text):
    unfolded = re.sub(r'\r?\n[ \t]', '', ics_text or '')
    return unfolded.splitlines()


def _ics_unescape(val):
    return (val or '').replace('\\n', ' ').replace('\\N', ' ').replace('\\,', ',').replace('\\;', ';').replace('\\\\', '\\').strip()


def _parse_ics_dt(raw_val, params, local_tz):
    val = (raw_val or '').strip()
    tzid = params.get('TZID', '')
    is_date = params.get('VALUE') == 'DATE' or re.fullmatch(r'\d{8}', val)
    if is_date:
        d = datetime.date(int(val[0:4]), int(val[4:6]), int(val[6:8]))
        dt = datetime.datetime(d.year, d.month, d.day, 0, 0, tzinfo=local_tz)
        return dt, True
    if val.endswith('Z'):
        dt = datetime.datetime.strptime(val[:15], '%Y%m%dT%H%M%S').replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(local_tz), False
    dt = datetime.datetime.strptime(val[:15], '%Y%m%dT%H%M%S')
    if tzid:
        try:
            import zoneinfo
            dt = dt.replace(tzinfo=zoneinfo.ZoneInfo(tzid)).astimezone(local_tz)
            return dt, False
        except Exception:
            pass
    return dt.replace(tzinfo=local_tz), False


def _expand_rrule(start_dt, end_dt, is_all_day, rrule_str, win_start, win_end, local_tz):
    rules = {}
    for part in rrule_str.split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            rules[k.upper()] = v
    freq = rules.get('FREQ', '').upper()
    if freq not in ('DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY'):
        return []
    interval = max(1, int(rules.get('INTERVAL', '1') or '1'))
    max_count = int(rules['COUNT']) if 'COUNT' in rules and rules['COUNT'].isdigit() else 500
    until_dt = None
    if 'UNTIL' in rules:
        try:
            until_dt, _ = _parse_ics_dt(rules['UNTIL'], {}, local_tz)
            if is_all_day:
                until_dt = until_dt + datetime.timedelta(days=1)
        except Exception:
            until_dt = None
    duration = (end_dt - start_dt) if end_dt and end_dt >= start_dt else (
        datetime.timedelta(days=1) if is_all_day else datetime.timedelta(hours=1)
    )
    byday_raw = rules.get('BYDAY', '')
    wd_map = {'MO': 0, 'TU': 1, 'WE': 2, 'TH': 3, 'FR': 4, 'SA': 5, 'SU': 6}
    bydays = [wd_map[d[-2:]] for d in byday_raw.split(',') if len(d) >= 2 and d[-2:] in wd_map]

    out = []
    emitted = 0
    if freq == 'WEEKLY' and bydays:
        # Step week by week from start_dt's week Monday
        base_week = start_dt - datetime.timedelta(days=start_dt.weekday())
        week_idx = 0
        while week_idx < 400 and emitted < max_count:
            wk_start = base_week + datetime.timedelta(weeks=week_idx * interval)
            if wk_start > win_end:
                break
            for wd in sorted(bydays):
                cand = wk_start + datetime.timedelta(days=wd)
                cand = cand.replace(hour=start_dt.hour, minute=start_dt.minute, second=start_dt.second)
                if cand < start_dt:
                    continue
                if until_dt and cand > until_dt:
                    return out
                emitted += 1
                if emitted > max_count:
                    return out
                cand_end = cand + duration
                if cand_end > win_start and cand <= win_end:
                    out.append((cand, cand_end))
            week_idx += 1
        return out

    cur = start_dt
    step = 0
    while cur <= win_end and emitted < max_count and step < 1000:
        if until_dt and cur > until_dt:
            break
        emitted += 1
        cur_end = cur + duration
        if cur_end > win_start and cur <= win_end:
            out.append((cur, cur_end))
        step += 1
        if freq == 'DAILY':
            cur = start_dt + datetime.timedelta(days=step * interval)
        elif freq == 'WEEKLY':
            cur = start_dt + datetime.timedelta(weeks=step * interval)
        elif freq == 'MONTHLY':
            total_m = (start_dt.year * 12 + (start_dt.month - 1)) + step * interval
            ny, nm = divmod(total_m, 12)
            nm += 1
            try:
                cur = start_dt.replace(year=ny, month=nm)
            except ValueError:
                continue
        elif freq == 'YEARLY':
            try:
                cur = start_dt.replace(year=start_dt.year + step * interval)
            except ValueError:
                continue
    return out


def parse_ics_events(ics_text, now_dt=None, days=7):
    local_tz = (now_dt.tzinfo if now_dt and now_dt.tzinfo else datetime.datetime.now().astimezone().tzinfo)
    now = now_dt.astimezone(local_tz) if now_dt else datetime.datetime.now(local_tz)
    win_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    win_end = win_start + datetime.timedelta(days=days)

    events = []
    in_event = False
    props = []
    for line in _unfold_ics(ics_text):
        u = line.strip()
        if u == 'BEGIN:VEVENT':
            in_event = True
            props = []
        elif u == 'END:VEVENT' and in_event:
            in_event = False
            ev = _build_event(props, win_start, win_end, local_tz)
            if ev:
                events.extend(ev)
        elif in_event and ':' in line:
            props.append(line)

    events.sort(key=lambda e: (e['start'], 0 if e['all_day'] else 1, e['summary']))
    return events


def _build_event(props, win_start, win_end, local_tz):
    summary = 'Busy'
    status = ''
    location = ''
    dtstart_raw = None
    dtstart_params = {}
    dtend_raw = None
    dtend_params = {}
    rrule_str = ''

    for line in props:
        left, val = line.split(':', 1)
        parts = left.split(';')
        name = parts[0].upper()
        params = {}
        for p in parts[1:]:
            if '=' in p:
                pk, pv = p.split('=', 1)
                params[pk.upper()] = pv.strip('"')
        if name == 'SUMMARY':
            summary = _ics_unescape(val) or 'Busy'
        elif name == 'STATUS':
            status = val.strip().upper()
        elif name == 'LOCATION':
            location = _ics_unescape(val)
        elif name == 'DTSTART':
            dtstart_raw, dtstart_params = val, params
        elif name == 'DTEND':
            dtend_raw, dtend_params = val, params
        elif name == 'RRULE':
            rrule_str = val.strip()

    if status == 'CANCELLED' or not dtstart_raw:
        return []
    try:
        start_dt, is_all_day = _parse_ics_dt(dtstart_raw, dtstart_params, local_tz)
        end_dt = _parse_ics_dt(dtend_raw, dtend_params, local_tz)[0] if dtend_raw else (
            start_dt + (datetime.timedelta(days=1) if is_all_day else datetime.timedelta(hours=1))
        )
    except Exception:
        return []

    occurrences = []
    if rrule_str:
        occurrences = _expand_rrule(start_dt, end_dt, is_all_day, rrule_str, win_start, win_end, local_tz)
    else:
        if end_dt > win_start and start_dt <= win_end:
            occurrences = [(start_dt, end_dt)]

    return [
        {
            'summary': summary[:120],
            'start': s,
            'end': e,
            'all_day': is_all_day,
            'location': location[:80],
        }
        for s, e in occurrences
    ]


def format_calendar_events(events, now_dt=None):
    local_tz = (now_dt.tzinfo if now_dt and now_dt.tzinfo else datetime.datetime.now().astimezone().tzinfo)
    now = now_dt.astimezone(local_tz) if now_dt else datetime.datetime.now(local_tz)
    today = now.date()
    tomorrow = today + datetime.timedelta(days=1)
    if not events:
        return 'No events scheduled over the next 7 days.'
    lines = []
    for ev in events[:12]:
        d = ev['start'].date()
        if d == today:
            day_str = 'Today'
        elif d == tomorrow:
            day_str = 'Tomorrow'
        else:
            day_str = ev['start'].strftime('%a %b %d')
        if ev['all_day']:
            t_str = 'All day'
        else:
            t_str = ev['start'].strftime('%I:%M %p').lstrip('0')
        loc = f" @ {ev['location']}" if ev.get('location') else ''
        lines.append(f"{day_str} {t_str}: {ev['summary']}{loc}")
    return '; '.join(lines)


def fetch_calendar_context():
    cfg = load_settings()
    url = (cfg.get('ical_url') or '').strip()
    if not url:
        return (
            None,
            'Google Calendar unlinked',
            'GOOGLE CALENDAR: No calendar link is configured yet. Tell the user to open "Setup & Memory" in the Jibo Reborn Dashboard and paste their Google Calendar "Secret address in iCal format". Do not invent events.',
        )
    if not is_safe_https_url(url):
        return (
            None,
            'Invalid calendar URL',
            'GOOGLE CALENDAR: The configured calendar URL is invalid. Ask the user to check their https:// Google Calendar iCal link in Setup & Memory.',
        )
    try:
        now_m = time.monotonic()
        if _CALENDAR_CACHE['url'] == url and now_m - _CALENDAR_CACHE['stamp'] < 120 and _CALENDAR_CACHE['text'] is not None:
            ics_text = _CALENDAR_CACHE['text']
        else:
            with _http() as s:
                r = s.get(url, timeout=5)
                r.raise_for_status()
                ics_text = r.text
            _CALENDAR_CACHE.update(url=url, stamp=now_m, text=ics_text)
        events = parse_ics_events(ics_text, days=7)
        formatted = format_calendar_events(events)
        now_str = datetime.datetime.now().strftime('%A, %B %d, %Y %I:%M %p').lstrip('0')
        short_note = f'Google Calendar · {len(events)} upcoming (7d)'
        prompt_block = (
            f'GOOGLE CALENDAR SCHEDULE (current local time is {now_str}; answer ONLY from these events, do not invent meetings): '
            f'{formatted}'
        )
        return formatted, short_note, prompt_block
    except Exception as e:
        return (
            None,
            f'Calendar fetch failed ({type(e).__name__})',
            'GOOGLE CALENDAR: Could not reach Google Calendar right now. Let the user know briefly and do not invent schedule items.',
        )


# ---------------- Opt-In PC Reader (Clipboard & Screen) ----------------

def read_clipboard_text():
    import win32clipboard
    win32clipboard.OpenClipboard()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
            txt = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            return ' '.join(str(txt or '').split())[:2500]
        return ''
    finally:
        win32clipboard.CloseClipboard()


def capture_pc_screen():
    from PIL import Image, ImageGrab
    im = ImageGrab.grab().convert('RGB')
    im.thumbnail((1280, 720), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format='JPEG', quality=82)
    raw = buf.getvalue()
    return base64.b64encode(raw).decode('ascii'), raw, im.size


# ---------------- Remote Jibo Reboot (SSH port 22) ----------------

def reboot_jibo(robot_ip, password=None):
    addr = ipaddress.ip_address(str(robot_ip or '').strip())
    if not (addr.is_private or addr.is_loopback):
        raise ValueError('Refusing SSH reboot to non-private IP address')
    pwd = (password if password is not None else load_settings().get('ssh_password')) or 'jibo'
    import paramiko
    sock = socket.create_connection((str(addr), 22), timeout=8)
    transport = paramiko.Transport(sock)
    try:
        transport.start_client(timeout=12)
        try:
            transport.auth_password('root', pwd)
        except paramiko.BadAuthenticationType as exc:
            if 'keyboard-interactive' in getattr(exc, 'allowed_types', []):
                transport.auth_interactive('root', lambda _t, _i, prompts: [pwd for _ in prompts])
            else:
                raise
        if not transport.is_authenticated():
            raise RuntimeError('SSH authentication failed')
        chan = transport.open_session(timeout=8)
        try:
            chan.settimeout(4)
            chan.exec_command("nohup sh -c 'sleep 1; /sbin/reboot || reboot' >/dev/null 2>&1 & echo REBOOT_OK")
            try:
                chan.recv(64)
            except ( socket.timeout, EOFError, OSError ):
                pass
        finally:
            try:
                chan.close()
            except Exception:
                pass
        return 'Reboot signal sent to Jibo'
    finally:
        try:
            transport.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass
