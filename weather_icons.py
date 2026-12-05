"""Supersampled Pillow graphics: 3D weather illustrations, UI icons, rounded cards, and map."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import io
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk
import requests

SCALE = 3  # 3x supersampling for crisp anti-aliased edges
APP_DIR = Path(__file__).resolve().parent
TILE_CACHE_DIR = APP_DIR / ".tile_cache"
KARNATAKA_GEO_PATH = APP_DIR / "india_karnataka_geo.json"
_TILE_SESSION = requests.Session()
_TILE_SESSION.headers.update({"User-Agent": "WeatherForecastApp/1.0"})
_TILE_EXECUTOR = ThreadPoolExecutor(max_workers=6)
_TILE_MEM_CACHE: dict[tuple[int, int, int], Image.Image] = {}
_TILE_INFLIGHT: set[tuple[int, int, int]] = set()
_DARK_LUT = [max(0, min(255, int((v - 26) * 4.2))) for v in range(256)]
_KARNATAKA_POLYS_CACHE: list[list[tuple[float, float]]] | None = None


def load_karnataka_polygons() -> list[list[tuple[float, float]]]:
    """Load simplified (lon, lat) polygon rings for Karnataka state."""
    global _KARNATAKA_POLYS_CACHE
    if _KARNATAKA_POLYS_CACHE is not None:
        return _KARNATAKA_POLYS_CACHE
    if KARNATAKA_GEO_PATH.exists():
        try:
            payload = json.loads(KARNATAKA_GEO_PATH.read_text(encoding="utf-8"))
            _KARNATAKA_POLYS_CACHE = [
                [(float(lon), float(lat)) for lon, lat in ring]
                for ring in payload.get("karnataka", [])
                if len(ring) >= 3
            ]
            return _KARNATAKA_POLYS_CACHE
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    _KARNATAKA_POLYS_CACHE = []
    return _KARNATAKA_POLYS_CACHE


def hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    """Convert #RRGGBB hex string to RGBA tuple."""
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def make_rounded_card(
    width: int,
    height: int,
    radius: int = 16,
    fill: str = "#202b3b",
    bg: str = "#0b131e",
    border_color: str | None = None,
    border_width: int = 1,
) -> ImageTk.PhotoImage:
    """Render an anti-aliased rounded rectangle card on a solid background."""
    w, h = max(2, width), max(2, height)
    sw, sh, sr = w * SCALE, h * SCALE, radius * SCALE
    img = Image.new("RGBA", (sw, sh), hex_to_rgba(bg))
    draw = ImageDraw.Draw(img)
    outline = hex_to_rgba(border_color) if border_color else None
    bw = border_width * SCALE if border_color else 0
    draw.rounded_rectangle(
        [0, 0, sw - 1, sh - 1],
        radius=sr,
        fill=hex_to_rgba(fill),
        outline=outline,
        width=bw,
    )
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


def _draw_sun_3d(canvas_img: Image.Image, cx: float, cy: float, r: float, rays: bool = True) -> None:
    """Composite a glowing 3D golden sun with optional capsule rays onto canvas_img."""
    # Soft warm ambient glow behind the sun
    glow_layer = Image.new("RGBA", canvas_img.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    glow_r = r * 1.55
    gdraw.ellipse(
        [cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r],
        fill=(255, 196, 40, 48),
    )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(2, r * 0.28)))
    canvas_img.alpha_composite(glow_layer)

    draw = ImageDraw.Draw(canvas_img)

    # 8 rounded 3D sun rays
    if rays:
        ray_inner = r * 1.24
        ray_outer = r * 1.62
        ray_w = max(4, r * 0.22)
        for i in range(8):
            angle = math.radians(i * 45)
            x1 = cx + math.cos(angle) * ray_inner
            y1 = cy + math.sin(angle) * ray_inner
            x2 = cx + math.cos(angle) * ray_outer
            y2 = cy + math.sin(angle) * ray_outer
            # Shadow ray
            draw.line([x1, y1 + ray_w * 0.18, x2, y2 + ray_w * 0.18], fill=(217, 130, 0, 220), width=int(ray_w))
            # Main golden ray
            draw.line([x1, y1, x2, y2], fill=(255, 206, 45, 255), width=int(ray_w))
            # Rounded caps
            cap_r = ray_w / 2.0
            for px, py in ((x1, y1), (x2, y2)):
                draw.ellipse([px - cap_r, py - cap_r, px + cap_r, py + cap_r], fill=(255, 212, 60, 255))

    # 3D sphere shading using concentric offset ellipses
    # Base warm orange-gold
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(246, 162, 14, 255))
    # Mid golden body shifted slightly up-left
    draw.ellipse(
        [cx - r * 0.94, cy - r * 0.96, cx + r * 0.88, cy + r * 0.86],
        fill=(255, 198, 40, 255),
    )
    # Upper-left specular highlight
    draw.ellipse(
        [cx - r * 0.72, cy - r * 0.78, cx + r * 0.42, cy + r * 0.36],
        fill=(255, 228, 102, 235),
    )
    # Soft glossy glint
    draw.ellipse(
        [cx - r * 0.52, cy - r * 0.60, cx - r * 0.05, cy - r * 0.14],
        fill=(255, 245, 175, 190),
    )


def _draw_moon_3d(canvas_img: Image.Image, cx: float, cy: float, r: float) -> None:
    """Composite a glowing crescent moon with subtle stars."""
    glow = Image.new("RGBA", canvas_img.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([cx - r * 1.45, cy - r * 1.45, cx + r * 1.45, cy + r * 1.45], fill=(140, 190, 255, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(2, r * 0.25)))
    canvas_img.alpha_composite(glow)

    moon_layer = Image.new("RGBA", canvas_img.size, (0, 0, 0, 0))
    mdraw = ImageDraw.Draw(moon_layer)
    mdraw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(226, 236, 255, 255))
    mdraw.ellipse([cx - r * 0.85, cy - r * 0.85, cx + r * 0.75, cy + r * 0.75], fill=(244, 248, 255, 255))
    # Carve crescent
    cut_r = r * 0.82
    cut_x = cx + r * 0.42
    cut_y = cy - r * 0.26
    mdraw.ellipse([cut_x - cut_r, cut_y - cut_r, cut_x + cut_r, cut_y + cut_r], fill=(0, 0, 0, 0))
    canvas_img.alpha_composite(moon_layer)

    # Small stars
    sdraw = ImageDraw.Draw(canvas_img)
    for sx, sy, sr in ((cx + r * 0.85, cy - r * 0.65, r * 0.11), (cx + r * 0.55, cy - r * 1.05, r * 0.08)):
        sdraw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(210, 230, 255, 230))


def _draw_cloud_3d(
    canvas_img: Image.Image,
    cx: float,
    cy: float,
    w: float,
    dark: bool = False,
) -> None:
    """Draw a soft volumetric 3D cloud centered around (cx, cy) with width w."""
    h = w * 0.56
    left = cx - w * 0.5
    bottom = cy + h * 0.46

    # Colors for standard white cloud vs storm cloud
    if dark:
        shadow_col = (128, 144, 166, 255)
        mid_col = (182, 196, 214, 255)
        top_col = (224, 232, 244, 255)
    else:
        shadow_col = (176, 192, 212, 255)
        mid_col = (232, 240, 249, 255)
        top_col = (255, 255, 255, 255)

    # Soft drop shadow below cloud
    sh_layer = Image.new("RGBA", canvas_img.size, (0, 0, 0, 0))
    sh_draw = ImageDraw.Draw(sh_layer)
    sh_draw.rounded_rectangle(
        [left + w * 0.08, bottom - h * 0.26, left + w * 0.92, bottom + h * 0.06],
        radius=h * 0.16,
        fill=(10, 18, 30, 75),
    )
    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=max(2, w * 0.04)))
    canvas_img.alpha_composite(sh_layer)

    def draw_puff_silhouette(draw: ImageDraw.ImageDraw, dy: float, col: tuple[int, int, int, int], shrink: float = 0.0) -> None:
        s = shrink * w
        # Base pill
        base_r = h * 0.28 - s * 0.3
        draw.rounded_rectangle(
            [left + s, bottom - base_r * 2 + dy, left + w - s, bottom + dy],
            radius=max(2, base_r),
            fill=col,
        )
        # Left lobe
        r1 = w * 0.22 - s * 0.3
        c1x, c1y = left + w * 0.28, bottom - h * 0.34 + dy
        draw.ellipse([c1x - r1, c1y - r1, c1x + r1, c1y + r1], fill=col)
        # Center tall dome
        r2 = w * 0.29 - s * 0.3
        c2x, c2y = left + w * 0.50, bottom - h * 0.48 + dy
        draw.ellipse([c2x - r2, c2y - r2, c2x + r2, c2y + r2], fill=col)
        # Right lobe
        r3 = w * 0.21 - s * 0.3
        c3x, c3y = left + w * 0.74, bottom - h * 0.30 + dy
        draw.ellipse([c3x - r3, c3y - r3, c3x + r3, c3y + r3], fill=col)

    draw = ImageDraw.Draw(canvas_img)
    draw_puff_silhouette(draw, dy=0, col=shadow_col, shrink=0.0)
    draw_puff_silhouette(draw, dy=-h * 0.06, col=mid_col, shrink=0.025)
    draw_puff_silhouette(draw, dy=-h * 0.11, col=top_col, shrink=0.07)


def _draw_raindrops(canvas_img: Image.Image, cx: float, cy: float, w: float) -> None:
    """Draw slanted cyan-blue 3D rain streaks beneath a cloud."""
    draw = ImageDraw.Draw(canvas_img)
    rw = max(3, int(w * 0.075))
    offsets = [(-0.22, 0.0), (0.0, 0.07), (0.22, -0.02)]
    for ox, oy in offsets:
        x1 = cx + ox * w
        y1 = cy + w * (0.20 + oy)
        x2 = x1 - w * 0.08
        y2 = y1 + w * 0.20
        draw.line([x1, y1, x2, y2], fill=(64, 186, 255, 255), width=rw)
        cap_r = rw / 2.0
        draw.ellipse([x1 - cap_r, y1 - cap_r, x1 + cap_r, y1 + cap_r], fill=(130, 215, 255, 255))
        draw.ellipse([x2 - cap_r, y2 - cap_r, x2 + cap_r, y2 + cap_r], fill=(45, 165, 245, 255))


def _draw_lightning(canvas_img: Image.Image, cx: float, cy: float, size: float) -> None:
    """Draw a bold golden lightning bolt."""
    draw = ImageDraw.Draw(canvas_img)
    pts = [
        (cx + size * 0.06, cy - size * 0.42),
        (cx - size * 0.22, cy + size * 0.04),
        (cx + size * 0.02, cy + size * 0.04),
        (cx - size * 0.12, cy + size * 0.46),
        (cx + size * 0.26, cy - size * 0.06),
        (cx + size * 0.02, cy - size * 0.06),
    ]
    # Subtle warm highlight / shadow
    draw.polygon([(x + size * 0.03, y + size * 0.03) for x, y in pts], fill=(210, 120, 0, 200))
    draw.polygon(pts, fill=(255, 208, 42, 255))


def _draw_snowflakes(canvas_img: Image.Image, cx: float, cy: float, w: float) -> None:
    """Draw soft snowflakes beneath a cloud."""
    draw = ImageDraw.Draw(canvas_img)
    r = max(2.5, w * 0.055)
    for ox, oy in ((-0.22, 0.25), (0.0, 0.34), (0.22, 0.25)):
        px = cx + ox * w
        py = cy + oy * w
        draw.ellipse([px - r, py - r, px + r, py + r], fill=(220, 244, 255, 245))


def _draw_mist_bars(canvas_img: Image.Image, cx: float, cy: float, w: float) -> None:
    """Draw translucent horizontal fog bars."""
    draw = ImageDraw.Draw(canvas_img)
    bw = max(3, int(w * 0.07))
    for i, span in enumerate((0.68, 0.54)):
        y = cy + w * (0.20 + i * 0.12)
        x1 = cx - w * span * 0.5
        x2 = cx + w * span * 0.5
        draw.line([x1, y, x2, y], fill=(175, 195, 218, 220), width=bw)


def make_weather_icon(icon_key: str, size: int = 44) -> ImageTk.PhotoImage:
    """Create a 3x-supersampled 3D-style weather icon as a PhotoImage."""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    cx, cy = s * 0.5, s * 0.5

    if icon_key == "sunny":
        _draw_sun_3d(img, cx, cy, r=s * 0.25, rays=True)
    elif icon_key == "clear_night":
        _draw_moon_3d(img, cx, cy, r=s * 0.27)
    elif icon_key == "partly_cloudy":
        _draw_sun_3d(img, cx + s * 0.13, cy - s * 0.12, r=s * 0.20, rays=True)
        _draw_cloud_3d(img, cx - s * 0.08, cy + s * 0.14, w=s * 0.58, dark=False)
    elif icon_key == "cloudy_night":
        _draw_moon_3d(img, cx + s * 0.14, cy - s * 0.13, r=s * 0.17)
        _draw_cloud_3d(img, cx - s * 0.04, cy + s * 0.10, w=s * 0.66, dark=False)
    elif icon_key == "cloudy":
        # Soft 3D cloud with warm sun peek so skies never look flat
        _draw_sun_3d(img, cx + s * 0.15, cy - s * 0.12, r=s * 0.16, rays=True)
        _draw_cloud_3d(img, cx - s * 0.03, cy + s * 0.09, w=s * 0.66, dark=False)
    elif icon_key == "rainy":
        _draw_cloud_3d(img, cx, cy - s * 0.06, w=s * 0.68, dark=False)
        _draw_raindrops(img, cx, cy - s * 0.02, w=s * 0.68)
    elif icon_key == "storm":
        # Standalone dramatic lightning or storm cloud + bolt
        if size <= 36:
            _draw_lightning(img, cx, cy, size=s * 0.78)
        else:
            _draw_cloud_3d(img, cx, cy - s * 0.09, w=s * 0.68, dark=True)
            _draw_lightning(img, cx, cy + s * 0.20, size=s * 0.42)
    elif icon_key == "snow":
        _draw_cloud_3d(img, cx, cy - s * 0.06, w=s * 0.68, dark=False)
        _draw_snowflakes(img, cx, cy - s * 0.02, w=s * 0.68)
    elif icon_key == "fog":
        _draw_cloud_3d(img, cx, cy - s * 0.08, w=s * 0.66, dark=False)
        _draw_mist_bars(img, cx, cy - s * 0.02, w=s * 0.66)
    else:
        _draw_sun_3d(img, cx, cy, r=s * 0.25, rays=True)

    out = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(out)


def make_logo_badge(size: int = 44) -> ImageTk.PhotoImage:
    """Create the top-left rounded wind-logo badge seen in the sidebar."""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 0.26, fill=hex_to_rgba("#2b384b"))

    # Stylized blue wind waves + small swirl dots
    lw = max(2, int(s * 0.075))
    c1 = (94, 178, 255, 255)
    c2 = (145, 208, 255, 255)

    # Top wind line with curl
    draw.line([s * 0.24, s * 0.36, s * 0.64, s * 0.36], fill=c2, width=lw)
    draw.arc([s * 0.54, s * 0.22, s * 0.72, s * 0.38], start=200, end=80, fill=c2, width=lw)
    # Middle wind line
    draw.line([s * 0.20, s * 0.50, s * 0.76, s * 0.50], fill=c1, width=lw)
    # Bottom wind line with downward curl
    draw.line([s * 0.28, s * 0.64, s * 0.66, s * 0.64], fill=c1, width=lw)
    draw.arc([s * 0.56, s * 0.62, s * 0.74, s * 0.78], start=270, end=140, fill=c1, width=lw)

    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def make_nav_icon(name: str, active: bool = False, size: int = 24) -> ImageTk.PhotoImage:
    """Draw crisp sidebar navigation icons: weather, cities, map, settings."""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    col = hex_to_rgba("#f0f4f8" if active else "#8a94a6")
    lw = max(2, int(s * 0.085))

    if name == "weather":
        # Small sun peeking behind cloud
        sun_col = hex_to_rgba("#f0f4f8" if active else "#8a94a6")
        draw.ellipse([s * 0.44, s * 0.14, s * 0.76, s * 0.46], fill=sun_col)
        # Cloud silhouette
        c_col = hex_to_rgba("#d8e2ee" if active else "#9da7b8")
        draw.rounded_rectangle([s * 0.16, s * 0.46, s * 0.78, s * 0.74], radius=s * 0.14, fill=c_col)
        draw.ellipse([s * 0.22, s * 0.32, s * 0.56, s * 0.66], fill=c_col)
        draw.ellipse([s * 0.46, s * 0.38, s * 0.72, s * 0.64], fill=c_col)
        # Rain dots
        for dx in (0.30, 0.46, 0.62):
            draw.line([s * dx, s * 0.79, s * (dx - 0.04), s * 0.88], fill=col, width=max(2, int(lw * 0.8)))

    elif name == "cities":
        # 3-bullet list icon
        for y_frac in (0.28, 0.50, 0.72):
            y = s * y_frac
            r = s * 0.055
            draw.ellipse([s * 0.18 - r, y - r, s * 0.18 + r, y + r], fill=col)
            draw.line([s * 0.32, y, s * 0.82, y], fill=col, width=lw)

    elif name == "map":
        # Folded 3-panel map outline
        pts = [
            (s * 0.14, s * 0.24),
            (s * 0.38, s * 0.18),
            (s * 0.62, s * 0.26),
            (s * 0.86, s * 0.18),
            (s * 0.86, s * 0.76),
            (s * 0.62, s * 0.84),
            (s * 0.38, s * 0.74),
            (s * 0.14, s * 0.82),
        ]
        draw.polygon(pts, outline=col, width=lw)
        draw.line([s * 0.38, s * 0.18, s * 0.38, s * 0.74], fill=col, width=lw)
        draw.line([s * 0.62, s * 0.26, s * 0.62, s * 0.84], fill=col, width=lw)

    elif name == "settings":
        # 3 horizontal slider lines with knobs
        sliders = [(0.26, 0.36), (0.50, 0.68), (0.74, 0.44)]
        for y_f, kx_f in sliders:
            y = s * y_f
            kx = s * kx_f
            draw.line([s * 0.16, y, s * 0.84, y], fill=col, width=lw)
            kr = s * 0.085
            draw.ellipse([kx - kr, y - kr, kx + kr, y + kr], fill=col)

    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def make_condition_icon(name: str, size: int = 18) -> ImageTk.PhotoImage:
    """Draw muted grey icons for Air Conditions: thermometer, wind, drop, uv."""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    col = hex_to_rgba("#9399a2")
    lw = max(2, int(s * 0.09))

    if name == "thermometer":
        draw.rounded_rectangle([s * 0.39, s * 0.12, s * 0.61, s * 0.64], radius=s * 0.11, outline=col, width=lw)
        draw.ellipse([s * 0.31, s * 0.56, s * 0.69, s * 0.90], outline=col, width=lw)
        draw.ellipse([s * 0.39, s * 0.64, s * 0.61, s * 0.82], fill=col)
        draw.line([s * 0.50, s * 0.30, s * 0.50, s * 0.68], fill=col, width=lw)

    elif name == "wind":
        draw.line([s * 0.14, s * 0.36, s * 0.72, s * 0.36], fill=col, width=lw)
        draw.arc([s * 0.58, s * 0.20, s * 0.82, s * 0.38], start=200, end=80, fill=col, width=lw)
        draw.line([s * 0.10, s * 0.52, s * 0.86, s * 0.52], fill=col, width=lw)
        draw.line([s * 0.20, s * 0.68, s * 0.70, s * 0.68], fill=col, width=lw)
        draw.arc([s * 0.56, s * 0.66, s * 0.80, s * 0.84], start=270, end=140, fill=col, width=lw)

    elif name == "drop":
        pts = [(s * 0.50, s * 0.12), (s * 0.22, s * 0.58), (s * 0.78, s * 0.58)]
        draw.polygon(pts, fill=col)
        draw.ellipse([s * 0.21, s * 0.40, s * 0.79, s * 0.88], fill=col)

    elif name == "uv":
        cx, cy = s * 0.5, s * 0.5
        r = s * 0.20
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
        for i in range(8):
            a = math.radians(i * 45)
            draw.line(
                [cx + math.cos(a) * s * 0.28, cy + math.sin(a) * s * 0.28,
                 cx + math.cos(a) * s * 0.40, cy + math.sin(a) * s * 0.40],
                fill=col,
                width=lw,
            )

    elif name == "search":
        draw.ellipse([s * 0.16, s * 0.16, s * 0.66, s * 0.66], outline=col, width=lw)
        draw.line([s * 0.58, s * 0.58, s * 0.84, s * 0.84], fill=col, width=lw)

    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


_WORLD_CONTINENTS = [
    # North America
    [(-168, 66), (-155, 71), (-130, 70), (-95, 73), (-78, 63), (-64, 60), (-55, 50), (-67, 45),
     (-75, 36), (-81, 25), (-83, 29), (-90, 29), (-97, 26), (-96, 19), (-87, 21), (-84, 10),
     (-79, 8), (-85, 11), (-93, 15), (-105, 20), (-111, 24), (-117, 32), (-124, 42), (-130, 54), (-148, 60)],
    # Greenland
    [(-52, 60), (-42, 60), (-20, 71), (-18, 81), (-48, 82), (-68, 76), (-56, 68)],
    # South America
    [(-78, 9), (-72, 12), (-62, 10), (-50, 1), (-35, -6), (-39, -16), (-41, -22), (-48, -28),
     (-55, -35), (-64, -42), (-67, -54), (-74, -52), (-74, -40), (-71, -30), (-70, -18), (-81, -5)],
    # UK & Ireland
    [(-6, 50), (1, 51), (1, 54), (-2, 58), (-7, 57), (-9, 52)],
    # Europe
    [(-9, 37), (-9, 43), (-2, 43), (-4, 48), (3, 51), (8, 55), (11, 59), (5, 61), (14, 68), (28, 71),
     (42, 67), (58, 68), (60, 52), (46, 44), (36, 45), (28, 41), (24, 38), (20, 39), (16, 38), (12, 44), (6, 43), (0, 39), (-5, 36)],
    # Africa
    [(-17, 15), (-16, 23), (-6, 36), (10, 37), (12, 33), (25, 32), (32, 31), (39, 21), (43, 12), (51, 12),
     (45, 2), (40, -10), (35, -24), (28, -33), (18, -35), (15, -24), (12, -12), (9, 4), (2, 6), (-8, 5), (-14, 10)],
    # Madagascar
    [(44, -25), (47, -25), (50, -15), (49, -12), (44, -18)],
    # Asia + India + SE Asia
    [(36, 36), (44, 41), (54, 44), (60, 54), (62, 68), (85, 74), (115, 74), (145, 71), (175, 66),
     (168, 60), (158, 52), (141, 53), (135, 44), (128, 35), (122, 40), (120, 32), (121, 24),
     (110, 20), (108, 12), (103, 2), (99, 8), (96, 16), (90, 22), (83, 17), (78, 8), (73, 18),
     (68, 24), (60, 25), (56, 26), (48, 30), (52, 22), (44, 13), (35, 28)],
    # Japan
    [(130, 31), (136, 34), (141, 38), (145, 44), (141, 45), (137, 37), (131, 34)],
    # Indonesia / Maritime SE Asia
    [(96, 5), (105, -6), (114, -8), (118, -2), (116, 4), (106, -1)],
    # Australia
    [(114, -22), (122, -17), (131, -12), (137, -15), (142, -11), (149, -20), (153, -28),
     (149, -37), (140, -38), (133, -33), (122, -34), (115, -34)],
    # New Zealand
    [(167, -46), (172, -43), (178, -37), (174, -35), (171, -41)],
]


_MAX_MERC_LAT = 85.05112878


def _world_px(width: int, zoom: float) -> float:
    return max(256.0, float(width) * zoom)


def geo_to_map_xy(
    lat: float,
    lon: float,
    width: int,
    height: int,
    zoom: float = 1.0,
    center_lon: float = 0.0,
    center_lat: float = 20.0,
) -> tuple[float, float]:
    """Project (lat, lon) onto Web Mercator map canvas coordinates."""
    wp = _world_px(width, zoom)

    def to_merc(la: float, lo: float) -> tuple[float, float]:
        la = max(-_MAX_MERC_LAT, min(_MAX_MERC_LAT, la))
        s = math.sin(math.radians(la))
        mx = (lo + 180.0) / 360.0 * wp
        my = (0.5 - math.log((1.0 + s) / (1.0 - s)) / (4.0 * math.pi)) * wp
        return mx, my

    px, py = to_merc(lat, lon)
    cx, cy = to_merc(center_lat, center_lon)
    return (width * 0.5 + (px - cx), height * 0.5 + (py - cy))


def map_xy_to_geo(
    x: float,
    y: float,
    width: int,
    height: int,
    zoom: float = 1.0,
    center_lon: float = 0.0,
    center_lat: float = 20.0,
) -> tuple[float, float]:
    """Invert Web Mercator canvas (x, y) back to (lat, lon)."""
    wp = _world_px(width, zoom)
    c_lat = max(-_MAX_MERC_LAT, min(_MAX_MERC_LAT, center_lat))
    s = math.sin(math.radians(c_lat))
    cx = (center_lon + 180.0) / 360.0 * wp
    cy = (0.5 - math.log((1.0 + s) / (1.0 - s)) / (4.0 * math.pi)) * wp

    mx = cx + (x - width * 0.5)
    my = cy + (y - height * 0.5)

    lon = (mx / wp) * 360.0 - 180.0
    lon = ((lon + 180.0) % 360.0) - 180.0
    n = math.pi - 2.0 * math.pi * (my / wp)
    lat = math.degrees(math.atan(0.5 * (math.exp(n) - math.exp(-n))))
    lat = max(-_MAX_MERC_LAT, min(_MAX_MERC_LAT, lat))
    return (lat, lon)


def _fetch_and_style_tile(tz: int, tx: int, ty: int) -> Image.Image | None:
    """Load styled map base tile (no blurry raster text) from disk cache or Esri server."""
    key = (tz, tx, ty)
    if key in _TILE_MEM_CACHE:
        return _TILE_MEM_CACHE[key]

    TILE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = TILE_CACHE_DIR / f"v3_{tz}_{tx}_{ty}.png"
    if cache_file.exists():
        try:
            tile = Image.open(cache_file).convert("RGBA")
            _TILE_MEM_CACHE[key] = tile
            return tile
        except OSError:
            pass

    base_url = f"https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{tz}/{ty}/{tx}"
    try:
        r_base = _TILE_SESSION.get(base_url, timeout=6)
        if r_base.status_code != 200:
            return None
        gray = Image.open(io.BytesIO(r_base.content)).convert("L").point(_DARK_LUT)
        styled = ImageOps.colorize(gray, black="#0e1724", mid="#263850", white="#6482a8").convert("RGBA")
        styled.save(cache_file, format="PNG")
        _TILE_MEM_CACHE[key] = styled
        return styled
    except Exception:
        return None


def _get_cached_or_ancestor_tile(tz: int, tx: int, ty: int) -> tuple[Image.Image | None, bool]:
    """Return exact cached tile (or upscaled cached ancestor) and whether exact tile is missing."""
    key = (tz, tx, ty)
    if key in _TILE_MEM_CACHE:
        return _TILE_MEM_CACHE[key], False

    cache_file = TILE_CACHE_DIR / f"v3_{tz}_{tx}_{ty}.png"
    if cache_file.exists():
        try:
            tile = Image.open(cache_file).convert("RGBA")
            _TILE_MEM_CACHE[key] = tile
            return tile, False
        except OSError:
            pass

    # Fallback: crop from cached lower-zoom ancestor while real tile downloads
    for anc_z in range(tz - 1, 0, -1):
        shift = tz - anc_z
        ax, ay = tx >> shift, ty >> shift
        anc = _TILE_MEM_CACHE.get((anc_z, ax, ay))
        if anc is not None:
            sub = 256.0 / (1 << shift)
            ox = (tx & ((1 << shift) - 1)) * sub
            oy = (ty & ((1 << shift) - 1)) * sub
            crop = anc.crop((ox, oy, ox + sub, oy + sub)).resize((256, 256), Image.Resampling.LANCZOS)
            return crop, True

    return None, True


def make_world_map_base(
    width: int,
    height: int,
    zoom: float = 1.0,
    center_lon: float = 0.0,
    center_lat: float = 20.0,
    on_tiles_ready=None,
) -> ImageTk.PhotoImage:
    """Render Web Mercator world map tiles with vector fallback and async tile loading."""
    w, h = max(100, width), max(100, height)
    wp = _world_px(w, zoom)
    tz = max(1, min(8, int(math.ceil(math.log2(wp / 256.0)))))
    n_tiles = 1 << tz
    tile_screen = wp / n_tiles

    c_lat = max(-_MAX_MERC_LAT, min(_MAX_MERC_LAT, center_lat))
    s = math.sin(math.radians(c_lat))
    cx = (center_lon + 180.0) / 360.0 * wp
    cy = (0.5 - math.log((1.0 + s) / (1.0 - s)) / (4.0 * math.pi)) * wp
    left_px = cx - w * 0.5
    top_px = cy - h * 0.5

    # Vector continent backdrop if tiles aren't cached yet
    img = Image.new("RGBA", (w, h), hex_to_rgba("#0e1724"))
    draw = ImageDraw.Draw(img)
    land_fill = (34, 50, 72, 255)
    land_edge = (56, 78, 108, 255)
    for poly in _WORLD_CONTINENTS:
        pts = [geo_to_map_xy(la, lo, w, h, zoom, center_lon, center_lat) for lo, la in poly]
        draw.polygon(pts, fill=land_fill, outline=land_edge)

    tx_start = int(math.floor(left_px / tile_screen))
    tx_end = int(math.floor((left_px + w) / tile_screen))
    ty_start = max(0, int(math.floor(top_px / tile_screen)))
    ty_end = min(n_tiles - 1, int(math.floor((top_px + h) / tile_screen)))

    missing: list[tuple[int, int, int]] = []
    # Also ensure zoom-1 world tiles are fetched once as fast global fallback
    if tz > 1:
        for fy in range(2):
            for fx in range(2):
                if (1, fx, fy) not in _TILE_MEM_CACHE and (1, fx, fy) not in _TILE_INFLIGHT:
                    missing.append((1, fx, fy))

    tile_px_size = max(1, int(math.ceil(tile_screen)) + 1)
    for ty in range(ty_start, ty_end + 1):
        for tx_raw in range(tx_start, tx_end + 1):
            tx = tx_raw % n_tiles
            tile_img, needs_fetch = _get_cached_or_ancestor_tile(tz, tx, ty)
            if needs_fetch and (tz, tx, ty) not in _TILE_INFLIGHT:
                missing.append((tz, tx, ty))
            if tile_img is not None:
                sx = int(round(tx_raw * tile_screen - left_px))
                sy = int(round(ty * tile_screen - top_px))
                resized = tile_img.resize((tile_px_size, tile_px_size), Image.Resampling.LANCZOS)
                img.paste(resized, (sx, sy))

    if missing and on_tiles_ready:
        to_fetch = missing[:18]
        for k in to_fetch:
            _TILE_INFLIGHT.add(k)

        def _fetch_batch():
            loaded_any = False
            try:
                futs = [_TILE_EXECUTOR.submit(_fetch_and_style_tile, z, x, y) for z, x, y in to_fetch]
                for fut in futs:
                    if fut.result() is not None:
                        loaded_any = True
            finally:
                for k in to_fetch:
                    _TILE_INFLIGHT.discard(k)
            if loaded_any:
                on_tiles_ready()

        _TILE_EXECUTOR.submit(_fetch_batch)

    # Rounded corner mask matching #202b3b card background
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, w - 1, h - 1], radius=12, fill=255)
    out = Image.new("RGBA", (w, h), hex_to_rgba("#202b3b"))
    out.paste(img, (0, 0), mask)
    return ImageTk.PhotoImage(out)


if __name__ == "__main__":
    import project2
    project2.main()
