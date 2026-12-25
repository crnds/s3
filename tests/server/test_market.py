"""BTC price + 24h chart, Open-Meteo weather parse and the Air4Thai station median."""
import unittest
from unittest import mock
from datetime import datetime, timedelta

import helpers  # noqa: F401  (puts server/ on sys.path)
from s3srv import market


def forecast(cur_time="2026-11-24T17:15", start="2026-11-24T00:00", hours=48, days=6):
    t0 = datetime.strptime(start, "%Y-%m-%dT%H:%M")
    times = [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)]
    d0 = t0.date()
    return {
        "current": {"time": cur_time, "temperature_2m": 33.3, "weather_code": 3},
        "hourly": {"time": times,
                   "temperature_2m": [20.0 + i * 0.5 for i in range(hours)],
                   "weather_code": [i % 4 for i in range(hours)]},
        "daily": {"time": [(d0 + timedelta(days=i)).isoformat() for i in range(days)],
                  "temperature_2m_max": [35.4 + i for i in range(days)],
                  "temperature_2m_min": [25.6 + i for i in range(days)],
                  "weather_code": [61] * days},
    }


class OpenMeteoWeather(unittest.TestCase):
    def test_current(self):
        w = market.parse_openmeteo_weather(forecast())
        self.assertEqual((w["tempC"], w["code"], w["condition"]), (33.3, 3, "Overcast"))
        self.assertEqual((w["high"], w["low"]), (35, 26))

    def test_hourly_starts_at_the_current_hour_and_has_eleven_slots(self):
        hourly = market.parse_openmeteo_weather(forecast())["hourly"]
        self.assertEqual(len(hourly), 11)
        self.assertEqual([h["h"] for h in hourly[:3]], [17, 18, 19])
        self.assertEqual(hourly[0], {"h": 17, "tempC": round(20.0 + 17 * 0.5), "code": 17 % 4})
        self.assertEqual(hourly[-1]["h"], 3)  # wraps past midnight

    def test_hourly_empty_when_the_series_does_not_reach_now(self):
        # No slot >= now: an empty row beats showing the oldest hours.
        doc = forecast(cur_time="2026-11-30T12:00")
        self.assertEqual(market.parse_openmeteo_weather(doc)["hourly"], [])

    def test_hourly_skips_null_temps_and_null_codes_read_minus_one(self):
        doc = forecast()
        doc["hourly"]["temperature_2m"][18] = None
        doc["hourly"]["weather_code"][19] = None
        hourly = market.parse_openmeteo_weather(doc)["hourly"]
        self.assertEqual([h["h"] for h in hourly[:2]], [17, 19])
        self.assertEqual(hourly[1]["code"], -1)
        self.assertEqual(len(hourly), 10)

    def test_daily_five_rows_sunday_zero(self):
        daily = market.parse_openmeteo_weather(forecast())["daily"]
        self.assertEqual(len(daily), 5)
        self.assertEqual(daily[0], {"wd": 2, "high": 35, "low": 26, "code": 61})  # Tue
        self.assertEqual([d["wd"] for d in daily], [2, 3, 4, 5, 6])

    def test_daily_missing_values(self):
        doc = forecast(days=2)
        doc["daily"]["temperature_2m_max"] = [None]
        w = market.parse_openmeteo_weather(doc)
        self.assertIsNone(w["high"])
        self.assertEqual(len(w["daily"]), 2)
        self.assertEqual(w["daily"][1], {"wd": 3, "high": None, "low": 27, "code": 61})

    def test_no_current_temperature_is_none(self):
        doc = forecast()
        doc["current"]["temperature_2m"] = None
        self.assertIsNone(market.parse_openmeteo_weather(doc))
        self.assertIsNone(market.parse_openmeteo_weather({}))

    def test_missing_series_still_gives_a_payload(self):
        w = market.parse_openmeteo_weather({"current": {"temperature_2m": 30}})
        self.assertEqual((w["code"], w["hourly"], w["daily"]), (-1, [], []))


class Air4Thai(unittest.TestCase):
    NOW = datetime(2026, 11, 24, 17, 30, tzinfo=market.BANGKOK_TZ)

    def station(self, pm25, lat=13.75, lon=100.50, when="2026-11-24 17:00"):
        date, time_ = when.split()
        return {"lat": str(lat), "long": str(lon),
                "AQILast": {"date": date, "time": time_, "PM25": {"value": str(pm25)},
                            "PM10": {"value": "-1"}, "O3": {"value": "-1"}}}

    def test_median_of_fresh_near_stations(self):
        doc = {"stations": [self.station(9.0), self.station(28.0), self.station(35.4),
                            self.station(200, lat=18.8),                   # Chiang Mai: too far
                            self.station(200, when="2026-11-24 10:00")]}   # stale
        self.assertEqual(market.parse_air4thai(doc, self.NOW), {"aqi": 86, "source": "air4thai"})

    def test_too_few_stations_is_none(self):
        doc = {"stations": [self.station(9.0), self.station(28.0)]}
        self.assertIsNone(market.parse_air4thai(doc, self.NOW))


class AqiFallback(unittest.TestCase):
    """fetch_aqi() with the network replaced: one answer (or exception) per URL."""

    AQICN_OK = {"status": "ok", "data": {"aqi": 114}}
    OPENMETEO_OK = {"current": {"us_aqi_pm2_5": 90}}
    AIR4THAI_OK = {"aqi": 130, "source": "air4thai"}

    def fetch(self, aqicn, air4thai=None, openmeteo=None, token="T"):
        self.calls = []

        def fake_json(url, *args, **kwargs):
            name = "aqicn" if "waqi.info" in url else "air4thai" if "air4thai" in url else "openmeteo"
            self.calls.append(name)
            answer = {"aqicn": aqicn, "air4thai": air4thai, "openmeteo": openmeteo}[name]
            if isinstance(answer, Exception):
                raise answer
            return answer

        with mock.patch.object(market, "fetch_json", fake_json), \
                mock.patch.object(market, "parse_air4thai", lambda doc: doc), \
                mock.patch.object(market, "aqicn_token", lambda: token), \
                mock.patch.object(market, "log_err"):
            return market.fetch_aqi()

    def test_aqicn_first_and_alone(self):
        self.assertEqual(self.fetch(self.AQICN_OK), {"aqi": 114, "source": "aqicn"})
        self.assertEqual(self.calls, ["aqicn"])

    def test_air4thai_when_aqicn_errors_refuses_or_has_no_reading(self):
        for bad in (OSError("down"), {"status": "error", "data": "Over quota"},
                    {"status": "ok", "data": {"aqi": "-"}}):
            with self.subTest(bad=bad):
                self.assertEqual(self.fetch(bad, self.AIR4THAI_OK), self.AIR4THAI_OK)

    def test_open_meteo_when_both_fail(self):
        for air4thai in (OSError("down"), None):
            with self.subTest(air4thai=air4thai):
                self.assertEqual(self.fetch(OSError("down"), air4thai, self.OPENMETEO_OK),
                                 {"aqi": 90, "source": "open-meteo"})

    def test_none_when_all_fail(self):
        self.assertIsNone(self.fetch(OSError("a"), OSError("b"), OSError("c")))
        self.assertEqual(self.calls, ["aqicn", "air4thai", "openmeteo"])

    def test_no_token_skips_aqicn(self):
        self.assertEqual(self.fetch(None, self.AIR4THAI_OK, token=None), self.AIR4THAI_OK)
        self.assertEqual(self.calls, ["air4thai"])


def kline(close):
    return [1798191900000, "1.0", "2.0", "0.5", close, "778.3", 1798192799999]


class BtcChart(unittest.TestCase):
    def test_closes_in_whole_dollars_oldest_first(self):
        self.assertEqual(market.parse_klines([kline("50374.99"), kline("50401.20")]), [50375, 50401])

    def test_bad_rows_are_skipped_and_too_few_is_none(self):
        self.assertEqual(market.parse_klines([kline("1.0"), [1], None, kline("x"), kline("nan"), kline("3.0")]), [1, 3])
        for doc in ([], [kline("5.0")], {"code": -1121, "msg": "Invalid symbol."}, None):
            with self.subTest(doc=doc):
                self.assertIsNone(market.parse_klines(doc))

    def test_the_line_ends_at_the_live_price(self):
        chart = [10, 20, 30]
        self.assertEqual(market.btc_payload({"price": 41.6, "changePct": 1.0}, chart, 60),
                         {"price": 41.6, "changePct": 1.0, "chart": [10, 20, 42]})
        self.assertEqual(chart, [10, 20, 30])  # the kept chart is not edited

    def test_no_chart_or_a_stale_one_is_left_out(self):
        btc = {"price": 41.6}
        self.assertEqual(market.btc_payload(btc, None, 0), btc)
        self.assertEqual(market.btc_payload(btc, [1, 2], market.BTC_CHART_MAX_AGE_SEC + 1), btc)


class MarketLoopBtc(unittest.TestCase):
    """market_loop's body run by hand, one entry of `ticks` per pass."""

    def run_ticks(self, ticks):
        self.now, sent = 1_800_000_000.0, []

        def answer(v):
            if isinstance(v, Exception):
                raise v
            return v

        def gated(body):
            for self.tick in ticks:
                self.now += self.tick.get("wait", 30)
                body()

        def set_state(key, value):
            if key == "btc":
                sent.append(value)

        with mock.patch.object(market, "activity_gated_loop", gated), \
                mock.patch.object(market, "state_set", set_state), \
                mock.patch.object(market, "battery_save_active", lambda: False), \
                mock.patch.object(market, "fetch_btc", lambda: answer(self.tick["btc"])), \
                mock.patch.object(market, "fetch_btc_chart", lambda: answer(self.tick.get("chart"))), \
                mock.patch.object(market, "fetch_weather", lambda: None), \
                mock.patch.object(market, "fetch_aqi", lambda: None), \
                mock.patch.object(market, "log_err"), \
                mock.patch.object(market.time, "time", lambda: self.now), \
                mock.patch.object(market.time, "sleep"):
            market.market_loop()
        return sent

    def test_chart_failure_keeps_the_price_and_the_last_chart(self):
        down = OSError("down")
        sent = self.run_ticks([{"btc": {"price": 5.0}, "chart": down},
                               {"btc": {"price": 6.0}, "chart": [1, 2, 3]},
                               {"btc": {"price": 7.0}, "chart": down, "wait": 400},
                               {"btc": {"price": 8.0}, "chart": down, "wait": 3600}])
        self.assertEqual(sent, [{"price": 5.0}, {"price": 6.0, "chart": [1, 2, 6]},
                                {"price": 7.0, "chart": [1, 2, 7]}, {"price": 8.0}])

    def test_price_failure_sends_nothing_and_loses_no_chart(self):
        sent = self.run_ticks([{"btc": OSError("down"), "chart": [1, 2, 3]}, {"btc": {"price": 6.0}}])
        self.assertEqual(sent, [{"price": 6.0, "chart": [1, 2, 6]}])


if __name__ == "__main__":
    unittest.main()
