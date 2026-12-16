#!/usr/bin/env python3
"""Live Pune weather for Vithoba F5 (Neo-Pune).

Open-Meteo forecast + air-quality APIs: free, no key, no account. One small request pair every
15 minutes from a background thread, only while F5 has been opened at least once. The last good
answer is cached in ~/cyberdeck-ui/weather_cache.json so a restart without internet still shows real
(labelled CACHED) weather; with neither, a clearly labelled offline simulation keeps the scene alive.
Nothing here can raise into the dashboard: every failure becomes a status string.
"""
from __future__ import annotations
import json, math, os, threading, time, datetime
import urllib.request, urllib.parse
from dataclasses import dataclass, field, replace
from pathlib import Path

PUNE = (18.5204, 73.8567)            # city centre (Shaniwar Wada area); override with VITHOBA_WEATHER_LATLON
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
AIR_URL = 'https://air-quality-api.open-meteo.com/v1/air-quality'
REFRESH_S = 900
RETRY_S = (30, 60, 120, 300, 600)
CACHE_MAX_AGE_S = 12 * 3600
USER_AGENT = 'Vithoba-cyberdeck/5.29 (personal dashboard)'

WMO = {0: 'CLEAR', 1: 'MAINLY CLEAR', 2: 'PARTLY CLOUDY', 3: 'OVERCAST', 45: 'FOG', 48: 'RIME FOG',
       51: 'LIGHT DRIZZLE', 53: 'DRIZZLE', 55: 'HEAVY DRIZZLE', 56: 'FREEZING DRIZZLE', 57: 'FREEZING DRIZZLE',
       61: 'LIGHT RAIN', 63: 'RAIN', 65: 'HEAVY RAIN', 66: 'FREEZING RAIN', 67: 'FREEZING RAIN',
       71: 'LIGHT SNOW', 73: 'SNOW', 75: 'HEAVY SNOW', 77: 'SNOW GRAINS', 80: 'SHOWERS', 81: 'RAIN SHOWERS',
       82: 'VIOLENT SHOWERS', 85: 'SNOW SHOWERS', 86: 'SNOW SHOWERS', 95: 'THUNDERSTORM', 96: 'STORM + HAIL',
       99: 'STORM + HAIL'}
COMPASS = ('N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW')


def compass(deg):
    try:
        return COMPASS[int((float(deg) % 360) / 22.5 + .5) % 16]
    except (TypeError, ValueError):
        return '--'


def _num(v, default=None):
    try:
        v = float(v)
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class WeatherReport:
    """Everything the scene and the weather tab need, already reduced to display values."""
    temp: float = 27.0
    feels: float = 29.0
    humidity: float = 80.0
    precip: float = 0.0            # mm in the last hour / current rate
    code: int = 3
    cloud: float = 70.0
    wind: float = 10.0             # km/h
    wind_dir: float = 250.0        # degrees, meteorological (from)
    is_day: bool = False
    aqi: float | None = None       # US AQI
    pm25: float | None = None
    sunrise: str = '06:21'
    sunset: str = '18:24'
    rain_chance: tuple = ()        # next 12 hours, percent
    updated: float = 0.0           # epoch seconds of the observation
    source: str = 'OFFLINE'        # LIVE / CACHED / OFFLINE
    note: str = ''

    # ---- visual reduction, used by the renderer
    @property
    def condition(self):
        c = WMO.get(int(self.code), 'OVERCAST')
        if self.aqi is not None and self.aqi >= 151 and self.rain_amount < .05 and int(self.code) < 45:
            return 'SMOG HAZE'
        if self.aqi is not None and self.aqi >= 101 and self.rain_amount < .05 and int(self.code) < 45:
            return 'HAZE'
        return c

    @property
    def rain_amount(self):
        code = int(self.code)
        base = 0.0
        if 51 <= code <= 57: base = .28
        elif code in (61, 80): base = .45
        elif code in (63, 81, 66): base = .7
        elif code in (65, 82, 67): base = .95
        elif code >= 95: base = 1.0
        rate = 1 - math.exp(-max(0.0, self.precip) / 3.0)
        return max(0.0, min(1.0, max(base, rate)))

    @property
    def storm(self):
        return int(self.code) >= 95

    @property
    def fog_amount(self):
        code = int(self.code)
        if code in (45, 48): return .85
        f = 0.0
        if self.humidity >= 96 and self.rain_amount < .1: f = .35
        return f

    @property
    def haze_amount(self):
        if self.aqi is None: return .1
        return max(0.0, min(1.0, (self.aqi - 60) / 140))

    @property
    def cloud_amount(self):
        return max(0.0, min(1.0, self.cloud / 100))

    def phase(self, now=None):
        """night / dawn / day / dusk from the live sunrise and sunset (local clock)."""
        now = now or datetime.datetime.now()
        m = now.hour * 60 + now.minute
        def mins(s, d):
            try:
                h, mm = s.split(':'); return int(h) * 60 + int(mm)
            except Exception:
                return d
        rise, sett = mins(self.sunrise, 381), mins(self.sunset, 1104)
        if rise - 35 <= m < rise + 45: return 'dawn'
        if rise + 45 <= m < sett - 50: return 'day'
        if sett - 50 <= m < sett + 40: return 'dusk'
        return 'night'

    def age_text(self, now=None):
        if not self.updated: return ''
        age = max(0, (now or time.time()) - self.updated)
        if age < 90: return 'JUST NOW'
        if age < 3600: return '%d MIN AGO' % (age // 60)
        return '%d H AGO' % (age // 3600)

    def as_cache(self):
        d = dict(self.__dict__); d['rain_chance'] = list(self.rain_chance); return d


def parse(forecast, air=None, now=None):
    """Open-Meteo JSON (documented shape) -> WeatherReport. Raises ValueError if unusable."""
    cur = (forecast or {}).get('current') or {}
    temp = _num(cur.get('temperature_2m'))
    code = _num(cur.get('weather_code'))
    if temp is None or code is None:
        raise ValueError('forecast has no current temperature/weather code')
    daily = forecast.get('daily') or {}
    def hhmm(lst):
        try:
            return str(lst[0]).split('T')[1][:5]
        except Exception:
            return None
    hourly = forecast.get('hourly') or {}
    times, probs = hourly.get('time') or [], hourly.get('precipitation_probability') or []
    chances = []
    stamp = str(cur.get('time') or '')[:13]
    start = 0
    for i, t in enumerate(times):
        if str(t)[:13] >= stamp:
            start = i; break
    for p in probs[start:start + 12]:
        v = _num(p, 0.0); chances.append(int(max(0, min(100, v))))
    acur = (air or {}).get('current') or {}
    return WeatherReport(
        temp=temp, feels=_num(cur.get('apparent_temperature'), temp), humidity=_num(cur.get('relative_humidity_2m'), 70.0),
        precip=max(0.0, _num(cur.get('precipitation'), _num(cur.get('rain'), 0.0))), code=int(code),
        cloud=_num(cur.get('cloud_cover'), 50.0), wind=max(0.0, _num(cur.get('wind_speed_10m'), 0.0)),
        wind_dir=_num(cur.get('wind_direction_10m'), 0.0), is_day=bool(_num(cur.get('is_day'), 0)),
        aqi=_num(acur.get('us_aqi')), pm25=_num(acur.get('pm2_5')),
        sunrise=hhmm(daily.get('sunrise')) or '06:21', sunset=hhmm(daily.get('sunset')) or '18:24',
        rain_chance=tuple(chances), updated=now or time.time(), source='LIVE')


def simulated(now=None):
    """Plausible Pune weather for the month, used only when there is no internet and no cache."""
    t = now or time.time()
    dt = datetime.datetime.fromtimestamp(t)
    m = dt.month
    if m in (6, 7, 8, 9):
        r = WeatherReport(temp=24.5, feels=26.0, humidity=92, precip=2.2, code=63, cloud=95, wind=18, wind_dir=250,
                          aqi=38, pm25=9, rain_chance=(80, 75, 70, 70, 65, 60, 60, 65, 70, 75, 70, 65))
    elif m in (10, 11):
        r = WeatherReport(temp=25.0, feels=26.0, humidity=70, precip=0, code=2, cloud=40, wind=7, wind_dir=90,
                          aqi=95, pm25=34, rain_chance=(10,) * 12)
    elif m in (12, 1, 2):
        r = WeatherReport(temp=17.0, feels=17.0, humidity=48, precip=0, code=1, cloud=10, wind=6, wind_dir=45,
                          aqi=162, pm25=78, rain_chance=(0,) * 12)
    else:
        r = WeatherReport(temp=33.0, feels=34.0, humidity=35, precip=0, code=1, cloud=20, wind=11, wind_dir=300,
                          aqi=120, pm25=45, rain_chance=(5,) * 12)
    return replace(r, is_day=6 <= dt.hour < 18, updated=0.0, source='OFFLINE', note='SIMULATED FOR %s' % dt.strftime('%B').upper())


def _fetch_json(url, params, timeout=8.0):
    q = url + '?' + urllib.parse.urlencode(params, safe=',')
    req = urllib.request.Request(q, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if getattr(r, 'status', 200) != 200:
            raise ValueError('HTTP %s' % r.status)
        data = r.read(400_000)
    return json.loads(data.decode('utf-8'))


def default_fetch(lat, lon):
    fc = _fetch_json(FORECAST_URL, {
        'latitude': '%.4f' % lat, 'longitude': '%.4f' % lon,
        'current': 'temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,rain,weather_code,'
                   'cloud_cover,wind_speed_10m,wind_direction_10m,is_day',
        'hourly': 'precipitation_probability', 'daily': 'sunrise,sunset',
        'timezone': 'Asia/Kolkata', 'forecast_days': '2'})
    try:
        air = _fetch_json(AIR_URL, {'latitude': '%.4f' % lat, 'longitude': '%.4f' % lon,
                                    'current': 'us_aqi,pm2_5', 'timezone': 'Asia/Kolkata'})
    except Exception:
        air = None                       # the weather is still worth showing without air quality
    return fc, air


def location():
    raw = os.environ.get('VITHOBA_WEATHER_LATLON', '')
    try:
        a, b = (float(x) for x in raw.split(','))
        if -90 <= a <= 90 and -180 <= b <= 180:
            return a, b
    except Exception:
        pass
    return PUNE


class WeatherFeed:
    """Background fetcher. snapshot() never blocks and never raises."""

    def __init__(self, cache_path=None, fetch=None, clock=time.time, latlon=None):
        self.cache_path = Path(cache_path) if cache_path else Path.home() / 'cyberdeck-ui' / 'weather_cache.json'
        self._fetch = fetch or default_fetch
        self._clock = clock
        self.latlon = latlon or location()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self.status = 'WAITING'
        self.failures = 0
        self._report = self._load_cache() or simulated(clock())

    # ---- cache
    def _load_cache(self):
        try:
            d = json.loads(self.cache_path.read_text())
            d['rain_chance'] = tuple(int(x) for x in d.get('rain_chance', ()))[:12]
            fields = WeatherReport.__dataclass_fields__
            r = WeatherReport(**{k: v for k, v in d.items() if k in fields})
            if self._clock() - float(r.updated) > CACHE_MAX_AGE_S:
                return None
            return replace(r, source='CACHED')
        except Exception:
            return None

    def _save_cache(self, r):
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_name('.' + self.cache_path.name + '.%d.tmp' % os.getpid())
            tmp.write_text(json.dumps(r.as_cache()))
            os.replace(tmp, self.cache_path)
        except Exception:
            pass

    # ---- one fetch, usable synchronously in tests
    def refresh(self):
        try:
            fc, air = self._fetch(*self.latlon)
            r = parse(fc, air, now=self._clock())
        except Exception as exc:
            self.failures += 1
            with self._lock:
                old = self._report
                if old.source == 'LIVE' and self._clock() - old.updated < CACHE_MAX_AGE_S:
                    self._report = replace(old, source='CACHED')
                self.status = 'OFFLINE: %s' % (type(exc).__name__,)
            return False
        with self._lock:
            self._report = r
            self.status = 'LIVE'
            self.failures = 0
        self._save_cache(r)
        return True

    def snapshot(self):
        with self._lock:
            return self._report

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name='vithoba-weather', daemon=True)
        self._thread.start()

    def poke(self):
        self._wake.set()

    def _run(self):
        while not self._stop.is_set():
            ok = self.refresh()
            wait = REFRESH_S if ok else RETRY_S[min(self.failures - 1, len(RETRY_S) - 1)]
            self._wake.wait(wait); self._wake.clear()

    def close(self):
        self._stop.set(); self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=1)


# Presets for the T key. None = live.
PRESETS = (
    ('LIVE', None, None),
    ('MONSOON NIGHT', WeatherReport(temp=24.2, feels=26, humidity=94, precip=5.5, code=65, cloud=100, wind=18, wind_dir=250, aqi=40, pm25=9,
                                    rain_chance=(90, 85, 80, 80, 70, 60, 55, 60, 70, 80, 85, 80), source='OVERRIDE'), 'night'),
    ('THUNDERSTORM', WeatherReport(temp=23.0, feels=24, humidity=96, precip=14, code=95, cloud=100, wind=34, wind_dir=230, aqi=35, pm25=8,
                                   rain_chance=(100, 95, 90, 70, 50, 40, 40, 45, 55, 60, 60, 55), source='OVERRIDE'), 'night'),
    ('SMOG DUSK', WeatherReport(temp=31.2, feels=33, humidity=38, precip=0, code=1, cloud=20, wind=7, wind_dir=315, aqi=168, pm25=88,
                                rain_chance=(5, 5, 0, 0, 0, 10, 10, 5, 0, 0, 0, 0), source='OVERRIDE'), 'dusk'),
    ('FOG DAWN', WeatherReport(temp=18.4, feels=18, humidity=99, precip=0, code=45, cloud=100, wind=3, wind_dir=90, aqi=74, pm25=24,
                               rain_chance=(10,) * 12, source='OVERRIDE'), 'dawn'),
    ('CLEAR NIGHT', WeatherReport(temp=21.0, feels=21, humidity=55, precip=0, code=0, cloud=5, wind=5, wind_dir=45, aqi=62, pm25=18,
                                  rain_chance=(0,) * 12, source='OVERRIDE'), 'night'),
    ('OVERCAST DAY', WeatherReport(temp=27.5, feels=30, humidity=78, precip=0, code=3, cloud=90, wind=14, wind_dir=260, aqi=58, pm25=16,
                                   rain_chance=(30, 35, 40, 45, 40, 30, 20, 20, 25, 30, 35, 40), source='OVERRIDE'), 'day'),
)


def self_test():
    sample = {
        'current': {'time': '2026-09-28T23:00', 'interval': 900, 'temperature_2m': 24.6, 'relative_humidity_2m': 94,
                    'apparent_temperature': 26.1, 'precipitation': 6.2, 'rain': 6.2, 'weather_code': 63, 'cloud_cover': 100,
                    'wind_speed_10m': 18.4, 'wind_direction_10m': 248, 'is_day': 0},
        'hourly': {'time': ['2026-09-28T%02d:00' % h for h in range(24)] + ['2026-09-29T%02d:00' % h for h in range(24)],
                   'precipitation_probability': list(range(48))},
        'daily': {'time': ['2026-09-28', '2026-09-29'], 'sunrise': ['2026-09-28T06:21', '2026-09-29T06:21'],
                  'sunset': ['2026-09-28T18:24', '2026-09-29T18:23']}}
    air = {'current': {'time': '2026-09-28T23:00', 'us_aqi': 42, 'pm2_5': 9.3}}
    r = parse(sample, air, now=1000.0)
    assert r.temp == 24.6 and r.code == 63 and r.aqi == 42 and r.sunset == '18:24'
    assert r.rain_chance[:3] == (23, 24, 25) and len(r.rain_chance) == 12
    assert r.condition == 'RAIN' and .6 < r.rain_amount <= 1 and compass(r.wind_dir) == 'WSW'
    assert r.phase(datetime.datetime(2026, 9, 28, 23, 0)) == 'night'
    assert r.phase(datetime.datetime(2026, 9, 28, 12, 0)) == 'day'
    assert r.phase(datetime.datetime(2026, 9, 28, 18, 30)) == 'dusk'
    for bad in ({}, {'current': {}}, {'current': {'temperature_2m': 'x', 'weather_code': 1}}):
        try:
            parse(bad); raise AssertionError('accepted bad data')
        except ValueError:
            pass
    smog = replace(r, code=1, precip=0, aqi=170)
    assert smog.condition == 'SMOG HAZE' and smog.haze_amount > .7
    print('Weather checks passed: parsing, conditions, phases, bad-data refusal.')


if __name__ == '__main__':
    import sys
    self_test()
    if '--live' in sys.argv:
        f = WeatherFeed(cache_path='/tmp/vithoba_weather_probe.json')
        print('fetch ok' if f.refresh() else 'fetch failed: ' + f.status)
        print(f.snapshot())
