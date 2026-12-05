"""Weather data fetching, formatting, and local settings persistence."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
import urllib.parse
import requests

API_KEY = "1a2002234fbc5b874041854526e6d7b4"
OWM_WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
OWM_FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

_SESSION = requests.Session()

APP_DIR = Path(__file__).resolve().parent
SETTINGS_PATH = APP_DIR / "settings.json"

DEFAULT_CITIES = ["Bengaluru", "Mysore"]
DEFAULT_SETTINGS = {
    "temp_unit": "C",       # "C" or "F"
    "wind_unit": "km/h",    # "km/h", "m/s", "mph"
    "pressure_unit": "hPa", # "hPa" or "inHg"
    "default_city": "",
    "saved_cities": list(DEFAULT_CITIES),
}

# WMO weather code mapping to (icon_key, short_label)
WMO_WEATHER_MAP: dict[int, tuple[str, str]] = {
    0: ("sunny", "Sunny"),
    1: ("sunny", "Sunny"),
    2: ("partly_cloudy", "Partly Cloudy"),
    3: ("cloudy", "Cloudy"),
    45: ("fog", "Foggy"),
    48: ("fog", "Foggy"),
    51: ("rainy", "Drizzle"),
    53: ("rainy", "Drizzle"),
    55: ("rainy", "Rainy"),
    56: ("rainy", "Rainy"),
    57: ("rainy", "Rainy"),
    61: ("rainy", "Rainy"),
    63: ("rainy", "Rainy"),
    65: ("rainy", "Heavy Rain"),
    66: ("rainy", "Rainy"),
    67: ("rainy", "Rainy"),
    71: ("snow", "Snowy"),
    73: ("snow", "Snowy"),
    75: ("snow", "Snowy"),
    77: ("snow", "Snowy"),
    80: ("rainy", "Rainy"),
    81: ("rainy", "Rainy"),
    82: ("rainy", "Heavy Rain"),
    85: ("snow", "Snowy"),
    86: ("snow", "Snowy"),
    95: ("storm", "Storm"),
    96: ("storm", "Storm"),
    99: ("storm", "Storm"),
}


@dataclass
class HourlyPoint:
    time_label: str
    temp_c: float
    icon_key: str
    condition: str


@dataclass
class DailyPoint:
    day_label: str
    icon_key: str
    condition: str
    high_c: float
    low_c: float


@dataclass
class WeatherReport:
    city: str
    country: str
    lat: float
    lon: float
    temp_c: float
    feels_like_c: float
    humidity: int
    pressure_hpa: float
    visibility_km: float
    wind_ms: float
    wind_deg: int
    wind_gust_ms: float
    clouds_pct: int
    chance_of_rain: int
    uv_index: float
    condition: str
    icon_key: str
    is_day: bool
    sunrise_str: str
    sunset_str: str
    timezone_name: str
    hourly: list[HourlyPoint] = field(default_factory=list)
    daily: list[DailyPoint] = field(default_factory=list)


def load_settings() -> dict:
    """Load persisted user settings, falling back to defaults."""
    settings = dict(DEFAULT_SETTINGS)
    settings["saved_cities"] = list(DEFAULT_CITIES)
    if SETTINGS_PATH.exists():
        try:
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key in DEFAULT_SETTINGS:
                    if key in loaded:
                        settings[key] = loaded[key]
        except (OSError, json.JSONDecodeError):
            pass
    if not isinstance(settings.get("saved_cities"), list) or not settings["saved_cities"]:
        settings["saved_cities"] = list(DEFAULT_CITIES)
    return settings


def save_settings(settings: dict) -> None:
    """Persist user settings to disk."""
    try:
        SETTINGS_PATH.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError:
        pass


def format_temp(temp_c: float, unit: str = "C", with_unit: bool = False) -> str:
    """Convert Celsius temperature to the selected unit string."""
    val = temp_c * 9.0 / 5.0 + 32.0 if unit == "F" else temp_c
    suffix = f"°{unit}" if with_unit else "°"
    return f"{round(val)}{suffix}"


def convert_temp_value(temp_c: float, unit: str = "C") -> int:
    """Return rounded numeric temperature in the requested unit."""
    val = temp_c * 9.0 / 5.0 + 32.0 if unit == "F" else temp_c
    return round(val)


def format_wind(wind_ms: float, unit: str = "km/h") -> str:
    """Convert m/s wind speed into the selected display unit."""
    if unit == "m/s":
        return f"{wind_ms:.1f} m/s"
    if unit == "mph":
        return f"{wind_ms * 2.23694:.1f} mph"
    return f"{wind_ms * 3.6:.1f} km/h"


def format_pressure(pressure_hpa: float, unit: str = "hPa") -> str:
    """Format atmospheric pressure in hPa or inHg."""
    if unit == "inHg":
        return f"{pressure_hpa * 0.02953:.2f} inHg"
    return f"{round(pressure_hpa)} hPa"


def wind_direction_label(deg: int) -> str:
    """Map wind azimuth degrees to 8-point compass direction."""
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return dirs[round((deg % 360) / 45.0) % 8]


def _owm_to_icon_and_label(weather_id: int, main: str, is_day: bool) -> tuple[str, str]:
    """Map OpenWeatherMap condition ID to internal icon key and clean label."""
    if 200 <= weather_id < 300:
        return ("storm", "Storm")
    if 300 <= weather_id < 600:
        return ("rainy", "Rainy")
    if 600 <= weather_id < 700:
        return ("snow", "Snowy")
    if 700 <= weather_id < 800:
        return ("fog", "Foggy")
    if weather_id in (800, 801):
        return ("sunny" if is_day else "clear_night", "Sunny" if is_day else "Clear")
    if weather_id == 802:
        return ("partly_cloudy" if is_day else "cloudy_night", "Partly Cloudy")
    return ("cloudy", "Cloudy")


def _wmo_to_icon_and_label(code: int, is_day: bool = True) -> tuple[str, str]:
    icon, label = WMO_WEATHER_MAP.get(code, ("cloudy", "Cloudy"))
    if not is_day:
        if icon == "sunny":
            return ("clear_night", "Clear")
        if icon == "partly_cloudy":
            return ("cloudy_night", label)
    return (icon, label)


def _format_hhmm(iso_ts: str) -> str:
    """Format ISO timestamp like '2026-12-05T06:51' into '6:51 AM'."""
    try:
        dt = datetime.fromisoformat(iso_ts)
        return dt.strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return "--"


def _fetch_open_meteo(lat: float, lon: float) -> dict | None:
    """Fetch 7-day daily, hourly, and UV/precipitation data from Open-Meteo."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
            "weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m,surface_pressure"
        ),
        "hourly": "temperature_2m,weather_code,precipitation_probability,uv_index",
        "daily": (
            "weather_code,temperature_2m_max,temperature_2m_min,"
            "uv_index_max,precipitation_probability_max,sunrise,sunset"
        ),
        "forecast_days": 7,
        "timezone": "auto",
    }
    for _attempt in range(2):
        try:
            resp = _SESSION.get(OPEN_METEO_URL, params=params, timeout=8)
            if resp.status_code == 200:
                return resp.json()
        except requests.RequestException:
            continue
    return None


def _fetch_owm_forecast_fallback(lat: float, lon: float) -> list[HourlyPoint]:
    """Fallback 3-hour forecast from OpenWeatherMap when Open-Meteo is unreachable."""
    url = f"{OWM_FORECAST_URL}?lat={lat}&lon={lon}&appid={API_KEY}&units=metric"
    points: list[HourlyPoint] = []
    try:
        resp = _SESSION.get(url, timeout=8)
        if resp.status_code != 200:
            return points
        payload = resp.json()
        for entry in payload.get("list", [])[:6]:
            dt_txt = entry.get("dt_txt", "")
            try:
                dt = datetime.strptime(dt_txt, "%Y-%m-%d %H:%M:%S")
                label = dt.strftime("%I:%M %p").lstrip("0")
            except ValueError:
                label = dt_txt[-8:-3]
            w = entry.get("weather", [{}])[0]
            icon, cond = _owm_to_icon_and_label(int(w.get("id", 800)), w.get("main", ""), True)
            points.append(HourlyPoint(label, float(entry["main"]["temp"]), icon, cond))
    except (requests.RequestException, KeyError, ValueError):
        pass
    return points


def _build_weather_report(data: dict, fallback_name: str) -> WeatherReport:
    """Build a WeatherReport from an OpenWeatherMap current-weather JSON payload."""
    coord = data.get("coord", {})
    lat = float(coord.get("lat", 0.0))
    lon = float(coord.get("lon", 0.0))
    main = data.get("main", {})
    wind = data.get("wind", {})
    sys_info = data.get("sys", {})
    owm_weather = data.get("weather", [{}])[0]
    owm_id = int(owm_weather.get("id", 800))

    sunrise_ts = sys_info.get("sunrise")
    sunset_ts = sys_info.get("sunset")
    now_ts = data.get("dt", 0)
    is_day = True
    if sunrise_ts and sunset_ts and now_ts:
        is_day = sunrise_ts <= now_ts <= sunset_ts

    icon_key, cond_label = _owm_to_icon_and_label(owm_id, owm_weather.get("main", "Clear"), is_day)

    temp_c = float(main.get("temp", 0.0))
    feels_like_c = float(main.get("feels_like", temp_c))
    humidity = int(main.get("humidity", 0))
    pressure_hpa = float(main.get("pressure", 1013))
    visibility_km = round(float(data.get("visibility", 10000)) / 1000.0, 1)
    wind_ms = float(wind.get("speed", 0.0))
    wind_deg = int(wind.get("deg", 0))
    wind_gust_ms = float(wind.get("gust", wind_ms))
    clouds_pct = int(data.get("clouds", {}).get("all", 0))
    chance_of_rain = 0
    uv_index = 0.0
    sunrise_str = "--"
    sunset_str = "--"
    timezone_name = "Local"

    hourly_points: list[HourlyPoint] = []
    daily_points: list[DailyPoint] = []

    meteo = _fetch_open_meteo(lat, lon)
    if meteo:
        timezone_name = meteo.get("timezone_abbreviation", "Local")
        cur_m = meteo.get("current", {})
        if "is_day" in cur_m:
            is_day = bool(cur_m["is_day"])
        if "weather_code" in cur_m:
            wmo_icon, wmo_label = _wmo_to_icon_and_label(int(cur_m["weather_code"]), is_day)
            # Prefer bright 3D sun / partly cloudy when OWM reports clear or light cloud cover
            if is_day and (owm_id in (800, 801) or (800 <= owm_id <= 804 and clouds_pct <= 50)) and wmo_icon in ("cloudy", "partly_cloudy"):
                icon_key, cond_label = ("sunny", "Sunny")
            elif is_day and owm_id == 802 and wmo_icon == "cloudy":
                icon_key, cond_label = ("partly_cloudy", "Partly Cloudy")
            else:
                icon_key, cond_label = wmo_icon, wmo_label

        h_data = meteo.get("hourly", {})
        h_times = h_data.get("time", [])
        h_temps = h_data.get("temperature_2m", [])
        h_codes = h_data.get("weather_code", [])
        h_probs = h_data.get("precipitation_probability", [])
        h_uvs = h_data.get("uv_index", [])

        cur_time_str = cur_m.get("time", "")
        cur_hour_prefix = cur_time_str[:13]
        cur_idx = 0
        for idx, t_str in enumerate(h_times):
            if t_str.startswith(cur_hour_prefix):
                cur_idx = idx
                break

        if cur_idx < len(h_probs) and h_probs[cur_idx] is not None:
            chance_of_rain = int(h_probs[cur_idx])
        if cur_idx < len(h_uvs) and h_uvs[cur_idx] is not None:
            uv_index = float(h_uvs[cur_idx])

        today_date = (cur_time_str[:10] if len(cur_time_str) >= 10 else (h_times[0][:10] if h_times else ""))
        target_hours = [
            ("06:00", "6:00 AM"),
            ("09:00", "9:00 AM"),
            ("12:00", "12:00 PM"),
            ("15:00", "3:00 PM"),
            ("18:00", "6:00 PM"),
            ("21:00", "9:00 PM"),
        ]
        time_lookup = {t: i for i, t in enumerate(h_times)}
        for hhmm, label in target_hours:
            idx = time_lookup.get(f"{today_date}T{hhmm}")
            if idx is not None and idx < len(h_temps) and h_temps[idx] is not None:
                code = int(h_codes[idx]) if (idx < len(h_codes) and h_codes[idx] is not None) else 0
                slot_is_day = hhmm in ("06:00", "09:00", "12:00", "15:00", "18:00")
                h_icon, h_cond = _wmo_to_icon_and_label(code, slot_is_day)
                hourly_points.append(HourlyPoint(label, float(h_temps[idx]), h_icon, h_cond))

        d_data = meteo.get("daily", {})
        d_times = d_data.get("time", [])
        d_codes = d_data.get("weather_code", [])
        d_max = d_data.get("temperature_2m_max", [])
        d_min = d_data.get("temperature_2m_min", [])
        d_sr = d_data.get("sunrise", [])
        d_ss = d_data.get("sunset", [])

        if d_sr:
            sunrise_str = _format_hhmm(d_sr[0])
        if d_ss:
            sunset_str = _format_hhmm(d_ss[0])

        for i in range(min(7, len(d_times))):
            if i == 0:
                day_lbl = "Today"
            else:
                try:
                    day_lbl = datetime.strptime(d_times[i], "%Y-%m-%d").strftime("%a")
                except ValueError:
                    day_lbl = d_times[i]
            d_code = int(d_codes[i]) if i < len(d_codes) else 0
            d_icon, d_cond = _wmo_to_icon_and_label(d_code, True)
            hi = float(d_max[i]) if i < len(d_max) else temp_c
            lo = float(d_min[i]) if i < len(d_min) else temp_c
            daily_points.append(DailyPoint(day_lbl, d_icon, d_cond, hi, lo))

    if not hourly_points:
        hourly_points = _fetch_owm_forecast_fallback(lat, lon)

    if not daily_points:
        daily_points = [
            DailyPoint("Today", icon_key, cond_label, float(main.get("temp_max", temp_c)), float(main.get("temp_min", temp_c)))
        ]

    city_label = data.get("name") or fallback_name
    return WeatherReport(
        city=city_label,
        country=sys_info.get("country", ""),
        lat=lat,
        lon=lon,
        temp_c=temp_c,
        feels_like_c=feels_like_c,
        humidity=humidity,
        pressure_hpa=pressure_hpa,
        visibility_km=visibility_km,
        wind_ms=wind_ms,
        wind_deg=wind_deg,
        wind_gust_ms=wind_gust_ms,
        clouds_pct=clouds_pct,
        chance_of_rain=chance_of_rain,
        uv_index=uv_index,
        condition=cond_label,
        icon_key=icon_key,
        is_day=is_day,
        sunrise_str=sunrise_str,
        sunset_str=sunset_str,
        timezone_name=timezone_name,
        hourly=hourly_points,
        daily=daily_points,
    )


def fetch_weather_report(city: str) -> WeatherReport:
    """Fetch combined current + hourly + 7-day weather report for a city."""
    city = city.strip()
    if not city:
        raise ValueError("Please enter a city name.")

    url = f"{OWM_WEATHER_URL}?q={urllib.parse.quote_plus(city)}&appid={API_KEY}&units=metric"
    try:
        resp = _SESSION.get(url, timeout=8)
    except requests.RequestException as exc:
        raise ConnectionError(f"Network error: {exc}") from exc

    data = resp.json()
    if resp.status_code != 200 or str(data.get("cod")) != "200":
        raise ValueError(data.get("message", "City not found").capitalize())
    return _build_weather_report(data, city.title())


def fetch_weather_by_coords(lat: float, lon: float) -> WeatherReport:
    """Fetch combined weather report for geographic latitude and longitude."""
    url = f"{OWM_WEATHER_URL}?lat={lat:.4f}&lon={lon:.4f}&appid={API_KEY}&units=metric"
    try:
        resp = _SESSION.get(url, timeout=8)
    except requests.RequestException as exc:
        raise ConnectionError(f"Network error: {exc}") from exc

    data = resp.json()
    if resp.status_code != 200 or str(data.get("cod")) != "200":
        raise ValueError(data.get("message", "Location not found").capitalize())
    return _build_weather_report(data, f"{lat:.2f}, {lon:.2f}")


if __name__ == "__main__":
    import project2
    project2.main()
