"""Market and environment data the board shows but can't fetch itself (no
TLS on the board): BTC (Binance), Bangkok weather (Open-Meteo) and Bangkok
AQI (aqicn, else Air4Thai stations, else Open-Meteo CAMS), and market_loop."""

import math
import statistics
import time
from datetime import datetime, timedelta, timezone

from s3srv.common import USER_AGENT, fetch_json, load_secret, log_err
from s3srv.power import battery_save_active
from s3srv.state import activity_gated_loop, state_set

# BTC + Bangkok weather are fetched by the Mac (which has ample RAM + a TLS
# stack) and handed to the board inside /api/usage. The CYD has no PSRAM, so its
# 154KB framebuffer leaves too little contiguous heap for an on-device mbedTLS
# handshake — proxying these through the plain-HTTP endpoint it already polls
# avoids TLS on the board entirely.
BTC_URL = "https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT"
# The BTC sheet's 24h line: 97 closes 15 min apart = 24h end to end.
BTC_CHART_URL = "https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=15m&limit=97"
# Open-Meteo: current + hourly + daily so the board can render the Weather
# page (next 6h + next 5 days) without a second HTTPS call.
WEATHER_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=13.7563&longitude=100.5018"
    "&current=temperature_2m,weather_code"
    "&hourly=temperature_2m,weather_code"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min"
    "&timezone=Asia%2FBangkok&forecast_days=6"
)
# aqicn.org (World Air Quality Index project) — same Bangkok coords as the
# weather fetch above, geo-based so it's not tied to one named station.
AQICN_URL = "https://api.waqi.info/feed/geo:13.7563;100.5018/?token={token}"
# Keyless backup for aqicn (no AQICN_TOKEN, or it fails): Air4Thai, the Thai Pollution
# Control Department's station network (~80 stations in Bangkok, hourly).
# fetch_aqi_air4thai() converts each station's readings to US AQI and takes the
# median of the stations within AIR4THAI_RADIUS_KM of the weather coords.
AIR4THAI_URL = "https://air4thai.pcd.go.th/services/getNewAQI_JSON.php"
AQI_LAT, AQI_LON = 13.7563, 100.5018
AIR4THAI_RADIUS_KM = 15
AIR4THAI_MIN_STATIONS = 3
AIR4THAI_MAX_AGE_SEC = 3 * 3600
BANGKOK_TZ = timezone(timedelta(hours=7))
# US EPA AQI breakpoints (C_lo, C_hi, I_lo, I_hi), PM2.5 per the 2024 revision.
# Air4Thai units: PM2.5/PM10 ug/m3, O3 ppb. Concentrations are truncated to the
# table's precision first (EPA rule), which closes the gaps between rows.
US_AQI_BREAKPOINTS = {
    "PM25": ((0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
             (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)),
    "PM10": ((0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
             (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)),
    "O3": ((0, 54, 0, 50), (55, 70, 51, 100), (71, 85, 101, 150),
           (86, 105, 151, 200), (106, 200, 201, 300)),
}
# Last resort if Air4Thai fails too: Open-Meteo's CAMS model, PM2.5 sub-index
# only. Its combined us_aqi is ruled by modelled afternoon ozone that runs far
# high over Bangkok (165 at 17:00 on 2026-11-24, when the stations' readings
# gave ~86), and that was the number the board showed.
OPENMETEO_AQI_URL = (
    "https://air-quality-api.open-meteo.com/v1/air-quality"
    "?latitude=13.7563&longitude=100.5018&current=us_aqi_pm2_5&timezone=Asia%2FBangkok"
)
AQI_INTERVAL_SEC = 900  # battery save too: one small request
# 30s on AC: the BTC sheet is a price page, and with the board's 20s poll the
# number on it is at most ~50s old. One small request each; the 24h chart moves
# slowly, so it has its own longer interval.
# On battery: stretch (3 min price / 15 min chart / 30 min weather) so the Mac
# isn't doing continuous HTTPS while trying to idle; pairs with the board's
# Battery Save 2 min usage-poll floor.
BTC_INTERVAL_SEC = 30
BTC_INTERVAL_BATTERY_SEC = 180
BTC_CHART_INTERVAL_SEC = 300
BTC_CHART_INTERVAL_BATTERY_SEC = 900
BTC_CHART_MAX_AGE_SEC = 3600  # an older chart is dropped, not shown as "the last 24h"
WEATHER_INTERVAL_SEC = 600
WEATHER_INTERVAL_BATTERY_SEC = 1800

_aqicn_token_warned = False


def aqicn_token():
    # load_secret(): AQICN_TOKEN env var, then secrets.local.json (repo root,
    # gitignored) -- same lookup order pull_giphy_cats.py uses for its
    # GIPHY_API_KEY. Warns once when there is none.
    global _aqicn_token_warned
    token = load_secret("AQICN_TOKEN")
    if not token and not _aqicn_token_warned:
        _aqicn_token_warned = True
        log_err("aqi: no AQICN_TOKEN in env or secrets.local.json -- "
                "using Air4Thai stations instead (free aqicn token: https://aqicn.org/data-platform/token/)")
    return token


def us_aqi(pollutant, conc):
    # One pollutant's US AQI sub-index, or None for a missing (<0) reading.
    if conc is None or conc < 0:
        return None
    table = US_AQI_BREAKPOINTS[pollutant]
    conc = math.floor(conc * 10) / 10 if pollutant == "PM25" else math.floor(conc)
    conc = min(conc, table[-1][1])
    for c_lo, c_hi, i_lo, i_hi in table:
        if conc <= c_hi:
            return round((i_hi - i_lo) / (c_hi - c_lo) * (conc - c_lo) + i_lo)
    return None


def _km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def _float_or_none(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fetch_aqi_air4thai():
    return parse_air4thai(fetch_json(AIR4THAI_URL, 8, headers=USER_AGENT))


def parse_air4thai(doc, now=None):
    """Median US AQI of the fresh stations within AIR4THAI_RADIUS_KM, or None
    with fewer than AIR4THAI_MIN_STATIONS. `now` (aware) is for tests."""
    now = now or datetime.now(BANGKOK_TZ)
    station_aqis = []
    for st in doc.get("stations") or []:
        lat, lon = _float_or_none(st.get("lat")), _float_or_none(st.get("long"))
        if lat is None or lon is None or _km(AQI_LAT, AQI_LON, lat, lon) > AIR4THAI_RADIUS_KM:
            continue
        last = st.get("AQILast") or {}
        try:
            stamp = datetime.strptime(f"{last.get('date')} {last.get('time')}", "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if (now - stamp.replace(tzinfo=BANGKOK_TZ)).total_seconds() > AIR4THAI_MAX_AGE_SEC:
            continue
        subs = [us_aqi(p, _float_or_none((last.get(p) or {}).get("value"))) for p in US_AQI_BREAKPOINTS]
        subs = [s for s in subs if s is not None]
        if subs:
            station_aqis.append(max(subs))
    if len(station_aqis) < AIR4THAI_MIN_STATIONS:
        log_err(f"aqi: Air4Thai has {len(station_aqis)} fresh stations within {AIR4THAI_RADIUS_KM} km")
        return None
    return {"aqi": round(statistics.median(station_aqis)), "source": "air4thai"}


def fetch_aqi_openmeteo():
    doc = fetch_json(OPENMETEO_AQI_URL, 8, headers=USER_AGENT)
    aqi = (doc.get("current") or {}).get("us_aqi_pm2_5")
    if not isinstance(aqi, (int, float)) or aqi < 0:
        return None
    return {"aqi": round(aqi), "source": "open-meteo"}


def fetch_aqi_aqicn():
    """aqicn.org's reading; None without a token. A refusal (bad key, over
    quota) comes back as HTTP 200 with the reason in "data"."""
    token = aqicn_token()
    if not token:
        return None
    doc = fetch_json(AQICN_URL.format(token=token), 8, headers=USER_AGENT)
    if doc.get("status") != "ok":
        log_err(f"aqi: aqicn refused: {str(doc.get('data'))[:80]}")
        return None
    aqi = (doc.get("data") or {}).get("aqi")
    if not isinstance(aqi, (int, float)) or aqi < 0:
        log_err("aqi: aqicn has no reading")
        return None
    return {"aqi": round(aqi), "source": "aqicn"}


def fetch_aqi():
    """The first source that answers: aqicn, Air4Thai's stations, then
    Open-Meteo's model. Every call starts at the top, so a backup only stands in
    until the next one. None when all fail (the caller keeps the last value)."""
    for name, fetch in (("aqicn", fetch_aqi_aqicn), ("Air4Thai", fetch_aqi_air4thai),
                        ("Open-Meteo", fetch_aqi_openmeteo)):
        try:
            aqi = fetch()
            if aqi:
                return aqi
        except Exception as e:
            log_err(f"aqi: {name} failed: {type(e).__name__}: {e}")
    return None


def fetch_btc():
    doc = fetch_json(BTC_URL, 8, headers=USER_AGENT)
    price = float(doc.get("lastPrice") or 0)
    if price <= 0:
        return None
    # changePct = Binance's rolling 24h change, drawn beside the price on the
    # S3's BTC card (the CYD ignores it).
    out = {"price": price}
    try:
        out["changePct"] = round(float(doc["priceChangePercent"]), 2)
    except (KeyError, TypeError, ValueError):
        pass
    return out


def fetch_btc_chart():
    return parse_klines(fetch_json(BTC_CHART_URL, 8, headers=USER_AGENT))


def parse_klines(rows):
    """Binance klines -> closes in whole dollars, oldest first; None when there
    are too few to draw a line. Row = [openTime, open, high, low, close, ...]."""
    closes = []
    for row in rows if isinstance(rows, list) else []:
        close = _float_or_none(row[4]) if isinstance(row, list) and len(row) > 4 else None
        if close is not None and math.isfinite(close) and close > 0:
            closes.append(round(close))
    return closes if len(closes) >= 2 else None


def btc_payload(btc, chart, chart_age_sec):
    """fetch_btc()'s dict plus "chart" (optional). The last point becomes the
    live price, so the line always ends at the number shown beside it."""
    if not chart or chart_age_sec > BTC_CHART_MAX_AGE_SEC:
        return btc
    return dict(btc, chart=chart[:-1] + [round(btc["price"])])


def wmo_condition(code):
    # Short condition labels for the Weather page header. Buckets match
    # drawWeatherIcon() so icon + text always describe the same condition.
    if code is None or code < 0:
        return ""
    if code == 0:
        return "Clear"
    if code == 1:
        return "Mainly Clear"
    if code == 2:
        return "Partly Cloudy"
    if code == 3:
        return "Overcast"
    if code in (45, 48):
        return "Fog"
    if 51 <= code <= 57:
        return "Drizzle"
    if 61 <= code <= 67:
        return "Rain"
    if 71 <= code <= 77:
        return "Snow"
    if 80 <= code <= 82:
        return "Showers"
    if 85 <= code <= 86:
        return "Snow Showers"
    if code >= 95:
        return "Thunderstorm"
    return "Cloudy"


def _iso_hour(ts):
    # "2026-07-20T17:00" or "2026-07-20 17:00" -> hour int, or None.
    if not ts or len(ts) < 13:
        return None
    try:
        return int(ts[11:13])
    except (TypeError, ValueError):
        return None


def _iso_wday(date_str):
    # YYYY-MM-DD -> tm_wday style (0=Sun .. 6=Sat).
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
        return (dt.weekday() + 1) % 7
    except (TypeError, ValueError):
        return 0


def weather_payload(temp_c, code, high=None, low=None, hourly=None, daily=None):
    # Shared shape for both providers — the board/simulator contract.
    # place is fixed Bangkok (hardcoded locale); not drawn on device.
    out = {
        "tempC": temp_c,
        "code": code if code is not None else -1,
        "condition": wmo_condition(code if code is not None else -1),
        "high": high,
        "low": low,
        "hourly": hourly or [],
        "daily": daily or [],
    }
    return out


def fetch_weather_openmeteo():
    return parse_openmeteo_weather(fetch_json(WEATHER_URL, 10))


def parse_openmeteo_weather(doc):
    """Open-Meteo forecast JSON -> weather_payload(), or None without a
    current temperature."""
    cur = doc.get("current") or {}
    if cur.get("temperature_2m") is None:
        return None
    code = cur.get("weather_code", -1)
    temp_c = cur["temperature_2m"]

    # Now + next 10 hours starting at the current hour (or the next future slot if
    # the exact current hour is missing from the series).
    hourly_out = []
    hdoc = doc.get("hourly") or {}
    h_times = hdoc.get("time") or []
    h_temps = hdoc.get("temperature_2m") or []
    h_codes = hdoc.get("weather_code") or []
    cur_time = cur.get("time") or ""
    # If no slot >= cur_time is found (the hourly series doesn't reach "now"),
    # falling back to 0 would silently show the oldest/stale hours at the
    # start of the window instead. Default past the end so the range below
    # comes up empty -- no hourly row beats a wrong one.
    start_i = len(h_times)
    for i, t in enumerate(h_times):
        if t[:13] >= cur_time[:13]:
            start_i = i
            break
    for i in range(start_i, min(start_i + 11, len(h_times))):
        h = _iso_hour(h_times[i])
        if h is None or i >= len(h_temps) or h_temps[i] is None:
            continue
        hc = h_codes[i] if i < len(h_codes) else -1
        hourly_out.append({
            "h": h,
            "tempC": round(h_temps[i]),
            "code": hc if hc is not None else -1,
        })

    # Today + next 4 days (5 rows on the Weather page).
    daily_out = []
    ddoc = doc.get("daily") or {}
    d_times = ddoc.get("time") or []
    d_max = ddoc.get("temperature_2m_max") or []
    d_min = ddoc.get("temperature_2m_min") or []
    d_codes = ddoc.get("weather_code") or []
    high = low = None
    for i in range(min(5, len(d_times))):
        hi = d_max[i] if i < len(d_max) else None
        lo = d_min[i] if i < len(d_min) else None
        dc = d_codes[i] if i < len(d_codes) else -1
        if i == 0:
            high = None if hi is None else round(hi)
            low = None if lo is None else round(lo)
        daily_out.append({
            "wd": _iso_wday(d_times[i]),
            "high": None if hi is None else round(hi),
            "low": None if lo is None else round(lo),
            "code": dc if dc is not None else -1,
        })

    return weather_payload(temp_c, code, high=high, low=low,
                           hourly=hourly_out, daily=daily_out)


def fetch_weather():
    try:
        return fetch_weather_openmeteo()
    except Exception as e:
        log_err(f"weather: Open-Meteo failed: {type(e).__name__}: {e}")
        return None


def market_intervals():
    if battery_save_active():
        return BTC_INTERVAL_BATTERY_SEC, WEATHER_INTERVAL_BATTERY_SEC, AQI_INTERVAL_SEC
    return BTC_INTERVAL_SEC, WEATHER_INTERVAL_SEC, AQI_INTERVAL_SEC


def btc_chart_interval():
    return BTC_CHART_INTERVAL_BATTERY_SEC if battery_save_active() else BTC_CHART_INTERVAL_SEC


def market_loop():
    # BTC 30s on AC / 3 min on battery, its chart 5 / 15 min; weather 10 min / 30 min; AQI 15 min
    # on both (an hourly-updating station gains nothing from polling faster).
    # Each keeps its last good value on failure so a transient outage doesn't
    # blank tiles.
    last_weather = 0.0
    last_aqi = 0.0
    btc_chart, last_chart = None, 0.0  # last good chart and when it was fetched

    def body():
        nonlocal last_weather, last_aqi, btc_chart, last_chart
        btc_iv, weather_iv, aqi_iv = market_intervals()
        # Chart before price, each on its own: neither failure blocks the other.
        # A failed chart is retried on the next price tick.
        if time.time() - last_chart >= btc_chart_interval():
            try:
                chart = fetch_btc_chart()
                if chart:
                    btc_chart, last_chart = chart, time.time()
            except Exception as e:
                log_err(f"market_loop btc chart: {type(e).__name__}: {e}")
        try:
            btc = fetch_btc()
            if btc:
                state_set("btc", btc_payload(btc, btc_chart, time.time() - last_chart))
        except Exception as e:
            log_err(f"market_loop btc: {type(e).__name__}: {e}")
        now = time.time()
        if now - last_weather >= weather_iv:
            last_weather = now
            try:
                weather = fetch_weather()
                if weather:
                    state_set("weather", weather)
            except Exception as e:
                log_err(f"market_loop weather: {type(e).__name__}: {e}")
        if now - last_aqi >= aqi_iv:
            last_aqi = now
            try:
                aqi = fetch_aqi()
                if aqi:
                    state_set("aqi", aqi)
            except Exception as e:
                log_err(f"market_loop aqi: {type(e).__name__}: {e}")
        time.sleep(btc_iv)

    activity_gated_loop(body)
