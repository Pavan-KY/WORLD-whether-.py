"""Professional Dark-Mode Weather Forecast Desktop App."""

from __future__ import annotations

import ctypes
import queue
import threading
import tkinter as tk
from tkinter import messagebox

from weather_api import (
    WeatherReport,
    convert_temp_value,
    fetch_weather_by_coords,
    fetch_weather_report,
    format_pressure,
    format_temp,
    format_wind,
    load_settings,
    save_settings,
    wind_direction_label,
)
from weather_icons import (
    geo_to_map_xy,
    load_karnataka_polygons,
    make_condition_icon,
    make_logo_badge,
    make_nav_icon,
    make_rounded_card,
    make_weather_icon,
    make_world_map_base,
    map_xy_to_geo,
)

# Clickable crisp city markers rendered directly on the map canvas (never blurry)
KARNATAKA_CITIES: list[tuple[str, float, float]] = [
    ("Bengaluru", 12.9716, 77.5946),
    ("Mysuru", 12.2958, 76.6394),
    ("Mangaluru", 12.9141, 74.8560),
    ("Hubballi", 15.3647, 75.1240),
    ("Belagavi", 15.8497, 74.4977),
    ("Kalaburagi", 17.3297, 76.8343),
    ("Shivamogga", 13.9299, 75.5681),
    ("Ballari", 15.1394, 76.9214),
    ("Davangere", 14.4644, 75.9218),
    ("Udupi", 13.3409, 74.7421),
    ("Tumakuru", 13.3379, 77.1173),
    ("Vijayapura", 16.8302, 75.7100),
    ("Raichur", 16.2120, 77.3439),
    ("Bidar", 17.9104, 77.5199),
    ("Hassan", 13.0033, 76.1004),
]

INDIA_MAJOR_CITIES: list[tuple[str, float, float]] = [
    ("New Delhi", 28.6139, 77.2090),
    ("Mumbai", 19.0760, 72.8777),
    ("Chennai", 13.0827, 80.2707),
    ("Hyderabad", 17.3850, 78.4867),
    ("Kolkata", 22.5726, 88.3639),
]

# Color Palette
BG_APP = "#0b131e"
BG_CARD = "#202b3b"
BG_ELEVATED = "#293649"
BORDER_SUBTLE = "#2c394d"
ACCENT_BLUE = "#0095ff"
ACCENT_BLUE_HOVER = "#1aa3ff"
TEXT_PRIMARY = "#f0f4f8"
TEXT_MUTED = "#9399a2"
FONT_FAMILY = "Segoe UI"


def _enable_windows_dark_titlebar(window: tk.Tk) -> None:
    """Apply dark title bar on Windows 10/11 when supported."""
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int)
            )
    except Exception:
        pass


class RoundedCanvasCard(tk.Canvas):
    """Canvas panel with an anti-aliased Pillow rounded-rectangle background."""

    def __init__(
        self,
        parent: tk.Widget,
        radius: int = 16,
        fill: str = BG_CARD,
        outer_bg: str = BG_APP,
        border_color: str | None = None,
        on_resize=None,
        **kwargs,
    ) -> None:
        super().__init__(parent, bg=outer_bg, highlightthickness=0, bd=0, **kwargs)
        self.radius = radius
        self.fill = fill
        self.outer_bg = outer_bg
        self.border_color = border_color
        self._on_resize = on_resize
        self._bg_img = None
        self._bg_id = None
        self._last_size = (0, 0)
        self.bind("<Configure>", self._handle_configure)

    def set_style(self, fill: str | None = None, border_color: str | None = None) -> None:
        if fill is not None:
            self.fill = fill
        self.border_color = border_color
        self._last_size = (0, 0)
        self._redraw_bg(self.winfo_width(), self.winfo_height())

    def _handle_configure(self, event: tk.Event) -> None:
        w, h = event.width, event.height
        if w < 4 or h < 4 or (w, h) == self._last_size:
            return
        self._last_size = (w, h)
        self._redraw_bg(w, h)
        if self._on_resize:
            self._on_resize(w, h)

    def _redraw_bg(self, w: int, h: int) -> None:
        if w < 4 or h < 4:
            return
        self._bg_img = make_rounded_card(
            w,
            h,
            radius=self.radius,
            fill=self.fill,
            bg=self.outer_bg,
            border_color=self.border_color,
            border_width=1,
        )
        if self._bg_id is None:
            self._bg_id = self.create_image(0, 0, anchor="nw", image=self._bg_img, tags=("card_bg",))
        else:
            self.itemconfig(self._bg_id, image=self._bg_img)
        self.tag_lower("card_bg")


class PillButton(tk.Canvas):
    """Anti-aliased rounded pill button."""

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command,
        width: int = 84,
        height: int = 26,
        fill: str = ACCENT_BLUE,
        hover_fill: str = ACCENT_BLUE_HOVER,
        outer_bg: str = BG_CARD,
        text_color: str = "#ffffff",
        font=(FONT_FAMILY, 9, "bold"),
        radius: int = 13,
    ) -> None:
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=outer_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._btn_w = width
        self._btn_h = height
        self._radius = radius
        self._fill = fill
        self._hover_fill = hover_fill
        self._outer_bg = outer_bg
        self._command = command
        self._img_normal = make_rounded_card(width, height, radius=radius, fill=fill, bg=outer_bg)
        self._img_hover = make_rounded_card(width, height, radius=radius, fill=hover_fill, bg=outer_bg)
        self._bg_item = self.create_image(0, 0, anchor="nw", image=self._img_normal)
        self._text_item = self.create_text(width / 2, height / 2, text=text, fill=text_color, font=font)

        self.bind("<Enter>", lambda _e: self.itemconfig(self._bg_item, image=self._img_hover))
        self.bind("<Leave>", lambda _e: self.itemconfig(self._bg_item, image=self._img_normal))
        self.bind("<Button-1>", lambda _e: self._command())

    def set_text(self, text: str) -> None:
        self.itemconfig(self._text_item, text=text)

    def set_colors(self, fill: str, hover_fill: str, text_color: str = "#ffffff") -> None:
        self._fill = fill
        self._hover_fill = hover_fill
        self._img_normal = make_rounded_card(self._btn_w, self._btn_h, radius=self._radius, fill=fill, bg=self._outer_bg)
        self._img_hover = make_rounded_card(self._btn_w, self._btn_h, radius=self._radius, fill=hover_fill, bg=self._outer_bg)
        self.itemconfig(self._bg_item, image=self._img_normal)
        self.itemconfig(self._text_item, fill=text_color)


class WeatherApp:
    """Main desktop weather dashboard application."""

    SEARCH_PLACEHOLDER = "Search for cities"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Weather Forecast App")
        self.root.geometry("1140x720")
        self.root.minsize(980, 650)
        self.root.configure(bg=BG_APP)
        _enable_windows_dark_titlebar(self.root)

        self.settings = load_settings()
        self.active_tab = "weather"
        self.show_more_air = False
        self.current_report: WeatherReport | None = None
        self.city_cache: dict[str, WeatherReport] = {}
        self._icon_refs: dict[str, object] = {}
        self._request_seq = 0
        self._hovered_today_slot: int | None = None
        self._today_hover_bg_img = None
        self._map_zoom = 1.0
        self._map_center_lon = 0.0
        self._map_center_lat = 20.0
        self._map_base_key = None
        self._map_base_photo = None
        self._map_focus_next = False
        self._map_drag_start: tuple[int, int] | None = None
        self._map_drag_last: tuple[int, int] | None = None
        self._map_dragged = False
        self._map_redraw_pending = False
        self._map_hover_city: str | None = None
        self._map_cursor_geo: tuple[float, float] | None = None
        self._map_pin_hits: list[tuple[float, float, str]] = []
        self._ui_queue: queue.SimpleQueue = queue.SimpleQueue()

        self._load_static_icons()
        self._build_shell()
        self._switch_tab("weather")
        self._drain_ui_queue()

        # Bring window cleanly to front on launch
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(250, lambda: self.root.attributes("-topmost", False))

        default_city = self.settings.get("default_city", "").strip()
        if default_city:
            self._load_city_async(default_city)

    def _load_static_icons(self) -> None:
        self._logo_img = make_logo_badge(44)
        self._nav_imgs = {
            name: {
                True: make_nav_icon(name, active=True, size=24),
                False: make_nav_icon(name, active=False, size=24),
            }
            for name in ("weather", "cities", "map", "settings")
        }
        self._cond_imgs = {
            "thermometer": make_condition_icon("thermometer", 18),
            "wind": make_condition_icon("wind", 18),
            "drop": make_condition_icon("drop", 18),
            "uv": make_condition_icon("uv", 18),
            "search": make_condition_icon("search", 16),
        }

    def _get_weather_icon(self, icon_key: str, size: int) -> object:
        cache_key = f"{icon_key}:{size}"
        if cache_key not in self._icon_refs:
            self._icon_refs[cache_key] = make_weather_icon(icon_key, size=size)
        return self._icon_refs[cache_key]

    # ------------------------------------------------------------------
    # Shell Layout: Sidebar + Main Content Area
    # ------------------------------------------------------------------
    def _build_shell(self) -> None:
        self.outer = tk.Frame(self.root, bg=BG_APP)
        self.outer.pack(fill="both", expand=True, padx=20, pady=20)

        # Left Rounded Sidebar
        self.sidebar = RoundedCanvasCard(self.outer, width=84, radius=18, fill=BG_CARD, outer_bg=BG_APP)
        self.sidebar.pack(side="left", fill="y", padx=(0, 18))
        self.sidebar.pack_propagate(False)

        # Logo Badge
        logo_lbl = tk.Label(self.sidebar, image=self._logo_img, bg=BG_CARD, bd=0, cursor="hand2")
        logo_lbl.place(x=20, y=22)
        logo_lbl.bind("<Button-1>", lambda _e: self._switch_tab("weather"))

        # Nav Items
        self._nav_widgets: dict[str, tuple[tk.Frame, tk.Label, tk.Label]] = {}
        nav_specs = [
            ("weather", "Weather"),
            ("cities", "Cities"),
            ("map", "Map"),
            ("settings", "Settings"),
        ]
        for idx, (key, title) in enumerate(nav_specs):
            y_pos = 104 + idx * 72
            item_frame = tk.Frame(self.sidebar, bg=BG_CARD, cursor="hand2")
            item_frame.place(x=6, y=y_pos, width=72, height=56)

            icon_lbl = tk.Label(item_frame, image=self._nav_imgs[key][False], bg=BG_CARD, bd=0, cursor="hand2")
            icon_lbl.pack(pady=(6, 2))
            text_lbl = tk.Label(
                item_frame,
                text=title,
                fg=TEXT_MUTED,
                bg=BG_CARD,
                font=(FONT_FAMILY, 9, "bold"),
                cursor="hand2",
            )
            text_lbl.pack()

            for w in (item_frame, icon_lbl, text_lbl):
                w.bind("<Button-1>", lambda _e, k=key: self._switch_tab(k))
                w.bind("<Enter>", lambda _e, k=key: self._on_nav_hover(k, True))
                w.bind("<Leave>", lambda _e, k=key: self._on_nav_hover(k, False))

            self._nav_widgets[key] = (item_frame, icon_lbl, text_lbl)

        # Right Main Stage
        self.stage = tk.Frame(self.outer, bg=BG_APP)
        self.stage.pack(side="left", fill="both", expand=True)

        # Build the 4 pages lazily/cleanly inside self.stage
        self.pages: dict[str, tk.Frame] = {}
        self._build_weather_page()
        self._build_cities_page()
        self._build_map_page()
        self._build_settings_page()

    def _on_nav_hover(self, key: str, entering: bool) -> None:
        if key == self.active_tab:
            return
        _, icon_lbl, text_lbl = self._nav_widgets[key]
        text_lbl.config(fg=TEXT_PRIMARY if entering else TEXT_MUTED)
        icon_lbl.config(image=self._nav_imgs[key][entering])

    def _switch_tab(self, tab_key: str) -> None:
        self.active_tab = tab_key
        for key, (_, icon_lbl, text_lbl) in self._nav_widgets.items():
            is_active = key == tab_key
            icon_lbl.config(image=self._nav_imgs[key][is_active])
            text_lbl.config(
                fg=TEXT_PRIMARY if is_active else TEXT_MUTED,
                font=(FONT_FAMILY, 9, "bold" if is_active else "normal"),
            )

        for key, frame in self.pages.items():
            if key == tab_key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()

        self.root.update_idletasks()
        if tab_key == "weather":
            self._render_weather_page()
        elif tab_key == "cities":
            self._refresh_cities_tab()
        elif tab_key == "map":
            self._render_map_tab()
        elif tab_key == "settings":
            self._render_settings_tab()

    # ------------------------------------------------------------------
    # Search Bar Helper
    # ------------------------------------------------------------------
    def _create_search_bar(self, parent: tk.Widget, on_submit) -> tuple[RoundedCanvasCard, tk.Entry, tk.Label]:
        bar = RoundedCanvasCard(parent, height=44, radius=12, fill=BG_CARD, outer_bg=BG_APP)
        bar.pack(fill="x", pady=(0, 12))
        bar.pack_propagate(False)

        entry = tk.Entry(
            bar,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            bd=0,
            font=(FONT_FAMILY, 11),
        )
        entry.insert(0, self.SEARCH_PLACEHOLDER)
        entry.pack(side="left", fill="both", expand=True, padx=(16, 8), pady=10)

        status_lbl = tk.Label(bar, text="", bg=BG_CARD, fg=TEXT_MUTED, font=(FONT_FAMILY, 9))
        status_lbl.pack(side="right", padx=(0, 6))

        search_btn = tk.Label(bar, image=self._cond_imgs["search"], bg=BG_CARD, cursor="hand2")
        search_btn.pack(side="right", padx=(0, 14))

        def on_focus_in(_e):
            if entry.get() == self.SEARCH_PLACEHOLDER:
                entry.delete(0, "end")
                entry.config(fg=TEXT_PRIMARY)

        def on_focus_out(_e):
            if not entry.get().strip():
                entry.delete(0, "end")
                entry.insert(0, self.SEARCH_PLACEHOLDER)
                entry.config(fg=TEXT_MUTED)

        def submit(_e=None):
            q = entry.get().strip()
            if q and q != self.SEARCH_PLACEHOLDER:
                on_submit(q)

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)
        entry.bind("<Return>", submit)
        search_btn.bind("<Button-1>", submit)
        return bar, entry, status_lbl

    # ------------------------------------------------------------------
    # Page 1: Weather Dashboard (Matches Reference Design)
    # ------------------------------------------------------------------
    def _build_weather_page(self) -> None:
        page = tk.Frame(self.stage, bg=BG_APP)
        self.pages["weather"] = page

        # Grid with 2 columns: left/center (~63%) and right (~37%)
        page.grid_columnconfigure(0, weight=63, uniform="col")
        page.grid_columnconfigure(1, weight=37, uniform="col")
        page.grid_rowconfigure(1, weight=1)

        # Top Search Bar spans left column only (just like screenshot)
        search_holder = tk.Frame(page, bg=BG_APP)
        search_holder.grid(row=0, column=0, sticky="ew", padx=(0, 18))
        _, self.weather_search_entry, self.weather_status_lbl = self._create_search_bar(
            search_holder, self._load_city_async
        )

        # Left/Center Column Container
        left_col = tk.Frame(page, bg=BG_APP)
        left_col.grid(row=1, column=0, sticky="nsew", padx=(0, 18))
        left_col.grid_rowconfigure(0, weight=36, minsize=186)
        left_col.grid_rowconfigure(1, weight=32, minsize=175)
        left_col.grid_rowconfigure(2, weight=32, minsize=175)
        left_col.grid_columnconfigure(0, weight=1)

        # 1. Hero Section (Canvas for zero clipping at any DPI)
        self.hero_canvas = tk.Canvas(left_col, height=186, bg=BG_APP, highlightthickness=0, bd=0)
        self.hero_canvas.grid(row=0, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.hero_canvas.bind("<Configure>", lambda _e: self._draw_hero())

        # 2. TODAY'S FORECAST Card
        self.today_card = RoundedCanvasCard(
            left_col,
            height=178,
            radius=16,
            fill=BG_CARD,
            outer_bg=BG_APP,
            on_resize=lambda _w, _h: self._draw_today_forecast(),
        )
        self.today_card.grid(row=1, column=0, sticky="nsew", pady=(0, 14))
        self.today_card.bind("<Motion>", self._on_today_hover)
        self.today_card.bind("<Leave>", self._on_today_leave)

        # 3. AIR CONDITIONS Card
        self.air_card = RoundedCanvasCard(
            left_col,
            height=176,
            radius=16,
            fill=BG_CARD,
            outer_bg=BG_APP,
            on_resize=lambda _w, _h: self._draw_air_conditions(),
        )
        self.air_card.grid(row=2, column=0, sticky="nsew")

        self.see_more_btn = PillButton(
            self.air_card,
            text="See more",
            command=self._toggle_see_more_air,
            width=78,
            height=24,
        )

        # Right Column: 7-DAY FORECAST Card (aligned below top search bar level)
        self.seven_day_card = RoundedCanvasCard(
            page,
            radius=16,
            fill=BG_CARD,
            outer_bg=BG_APP,
            on_resize=lambda _w, _h: self._draw_seven_day_forecast(),
        )
        self.seven_day_card.grid(row=1, column=1, sticky="nsew")

    def _toggle_see_more_air(self) -> None:
        self.show_more_air = not self.show_more_air
        self.see_more_btn.set_text("See less" if self.show_more_air else "See more")
        self._draw_air_conditions()

    def _render_weather_page(self) -> None:
        self.root.update_idletasks()
        self._draw_hero()
        self._draw_today_forecast()
        self._draw_air_conditions()
        self._draw_seven_day_forecast()

    def _draw_hero(self) -> None:
        c = self.hero_canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 40 or h < 40:
            return

        r = self.current_report
        t_unit = self.settings["temp_unit"]
        if r:
            city_txt = r.city
            rain_txt = f"Chance of rain: {r.chance_of_rain}%"
            temp_txt = format_temp(r.temp_c, t_unit, with_unit=False)
            icon_key = r.icon_key
        else:
            city_txt = "Search for a city"
            rain_txt = "Type any city name above to view live weather"
            temp_txt = "--°"
            icon_key = "sunny"

        # Left typography with generous spacing so temperature never clips
        c.create_text(14, 12, text=city_txt, anchor="nw", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 24 if not r else 26, "bold"))
        c.create_text(16, 60, text=rain_txt, anchor="nw", fill=TEXT_MUTED, font=(FONT_FAMILY, 11))
        c.create_text(14, h - 10, text=temp_txt, anchor="sw", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 42, "bold"))

        icon_size = max(110, min(152, int(h * 0.80)))
        hero_img = self._get_weather_icon(icon_key, icon_size)
        c.create_image(w - icon_size * 0.64, h * 0.50, image=hero_img, anchor="center")

    def _on_today_hover(self, event: tk.Event) -> None:
        r = self.current_report
        if not r or not r.hourly:
            return
        w = self.today_card.winfo_width()
        pad_x = 18
        usable_w = max(1, w - pad_x * 2)
        slots = r.hourly[:6]
        col_w = usable_w / max(1, len(slots))
        idx = int((event.x - pad_x) / col_w) if pad_x <= event.x <= (w - pad_x) and event.y >= 42 else None
        if idx is not None and not (0 <= idx < len(slots)):
            idx = None
        if idx != self._hovered_today_slot:
            self._hovered_today_slot = idx
            self._draw_today_forecast()

    def _on_today_leave(self, _event: tk.Event) -> None:
        if self._hovered_today_slot is not None:
            self._hovered_today_slot = None
            self._draw_today_forecast()

    def _draw_today_forecast(self) -> None:
        c = self.today_card
        c.delete("content")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 40 or h < 40:
            return

        r = self.current_report
        c.create_text(
            22,
            18,
            text="TODAY'S FORECAST",
            anchor="nw",
            fill=TEXT_MUTED,
            font=(FONT_FAMILY, 9, "bold"),
            tags=("content",),
        )

        if r and r.hourly and self._hovered_today_slot is not None and 0 <= self._hovered_today_slot < len(r.hourly[:6]):
            hovered_slot = r.hourly[self._hovered_today_slot]
            c.create_text(
                w - 22,
                18,
                text=f"{hovered_slot.time_label} • {hovered_slot.condition}",
                anchor="ne",
                fill=ACCENT_BLUE_HOVER,
                font=(FONT_FAMILY, 9, "bold"),
                tags=("content",),
            )

        if not r or not r.hourly:
            msg = "Search a city above to view today's forecast" if not r else "Loading forecast..."
            c.create_text(
                w / 2, h / 2 + 8, text=msg, fill=TEXT_MUTED, font=(FONT_FAMILY, 11), tags=("content",)
            )
            return

        slots = r.hourly[:6]
        count = len(slots)
        pad_x = 18
        usable_w = w - pad_x * 2
        col_w = usable_w / max(1, count)
        t_unit = self.settings["temp_unit"]

        top_y = 46
        bottom_y = h - 16
        mid_y = (top_y + bottom_y) / 2.0

        for idx, slot in enumerate(slots):
            cx = pad_x + col_w * (idx + 0.5)
            if idx == self._hovered_today_slot:
                hl_w = max(40, int(col_w - 10))
                hl_h = max(40, int(bottom_y - top_y))
                self._today_hover_bg_img = make_rounded_card(
                    hl_w, hl_h, radius=12, fill=BG_ELEVATED, bg=BG_CARD
                )
                c.create_image(cx, mid_y, image=self._today_hover_bg_img, anchor="center", tags=("content",))

            if idx > 0:
                div_x = pad_x + col_w * idx
                c.create_line(div_x, top_y + 4, div_x, bottom_y - 4, fill=BORDER_SUBTLE, width=1, tags=("content",))

            c.create_text(
                cx,
                top_y + 12,
                text=slot.time_label,
                fill=TEXT_PRIMARY if idx == self._hovered_today_slot else TEXT_MUTED,
                font=(FONT_FAMILY, 9, "bold"),
                tags=("content",),
            )
            icon = self._get_weather_icon(slot.icon_key, 42)
            c.create_image(cx, mid_y + 2, image=icon, tags=("content",))
            c.create_text(
                cx,
                bottom_y - 12,
                text=format_temp(slot.temp_c, t_unit),
                fill=TEXT_PRIMARY,
                font=(FONT_FAMILY, 15, "bold"),
                tags=("content",),
            )

    def _draw_air_conditions(self) -> None:
        c = self.air_card
        c.delete("content")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 40 or h < 40:
            return

        c.create_text(
            22,
            20,
            text="AIR CONDITIONS",
            anchor="nw",
            fill=TEXT_MUTED,
            font=(FONT_FAMILY, 9, "bold"),
            tags=("content",),
        )
        self.see_more_btn.place(x=w - 98, y=14)

        r = self.current_report
        t_unit = self.settings["temp_unit"]
        w_unit = self.settings["wind_unit"]
        p_unit = self.settings["pressure_unit"]

        if not self.show_more_air:
            metrics = [
                ("thermometer", "Real Feel", format_temp(r.feels_like_c, t_unit) if r else "--°"),
                ("wind", "Wind", format_wind(r.wind_ms, w_unit) if r else "--"),
                ("drop", "Chance of rain", f"{r.chance_of_rain}%" if r else "--%"),
                ("uv", "UV Index", f"{round(r.uv_index)}" if r else "--"),
            ]
            cols = 2
            rows = 2
            pad_x = 24
            col_w = (w - pad_x * 2) / cols
            row_h = (h - 56) / rows

            for i, (icon_name, label, val) in enumerate(metrics):
                row = i // cols
                col = i % cols
                x0 = pad_x + col * col_w
                y0 = 52 + row * row_h

                c.create_image(x0 + 8, y0 + 8, image=self._cond_imgs[icon_name], anchor="center", tags=("content",))
                c.create_text(
                    x0 + 24,
                    y0 + 8,
                    text=label,
                    anchor="w",
                    fill=TEXT_MUTED,
                    font=(FONT_FAMILY, 10),
                    tags=("content",),
                )
                c.create_text(
                    x0 + 24,
                    y0 + 34,
                    text=val,
                    anchor="w",
                    fill=TEXT_PRIMARY,
                    font=(FONT_FAMILY, 17, "bold"),
                    tags=("content",),
                )
        else:
            # Expanded 8-item Air Conditions view
            metrics = [
                ("Real Feel", format_temp(r.feels_like_c, t_unit)),
                ("Wind", f"{format_wind(r.wind_ms, w_unit)} {wind_direction_label(r.wind_deg)}"),
                ("Humidity", f"{r.humidity}%"),
                ("UV Index", f"{r.uv_index:.1f}"),
                ("Pressure", format_pressure(r.pressure_hpa, p_unit)),
                ("Visibility", f"{r.visibility_km:.1f} km"),
                ("Cloud Cover", f"{r.clouds_pct}%"),
                ("Sunrise / Sunset", f"{r.sunrise_str} / {r.sunset_str}"),
            ]
            cols = 4
            rows = 2
            pad_x = 22
            col_w = (w - pad_x * 2) / cols
            row_h = (h - 58) / rows
            for i, (label, val) in enumerate(metrics):
                row = i // cols
                col = i % cols
                x0 = pad_x + col * col_w
                y0 = 54 + row * row_h
                c.create_text(x0, y0, text=label, anchor="nw", fill=TEXT_MUTED, font=(FONT_FAMILY, 9), tags=("content",))
                c.create_text(
                    x0,
                    y0 + 20,
                    text=val,
                    anchor="nw",
                    fill=TEXT_PRIMARY,
                    font=(FONT_FAMILY, 12 if len(val) > 10 else 14, "bold"),
                    tags=("content",),
                )

    def _draw_seven_day_forecast(self) -> None:
        c = self.seven_day_card
        c.delete("content")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 40 or h < 40:
            return

        c.create_text(
            22,
            22,
            text="7-DAY FORECAST",
            anchor="nw",
            fill=TEXT_MUTED,
            font=(FONT_FAMILY, 9, "bold"),
            tags=("content",),
        )

        r = self.current_report
        if not r or not r.daily:
            c.create_text(
                w / 2,
                h / 2,
                text="Search a city to view\n7-day forecast",
                fill=TEXT_MUTED,
                font=(FONT_FAMILY, 11),
                justify="center",
                tags=("content",),
            )
            return

        days = r.daily[:7]
        pad_x = 22
        top_y = 54
        bottom_y = h - 16
        row_h = (bottom_y - top_y) / max(1, len(days))
        t_unit = self.settings["temp_unit"]

        for idx, day in enumerate(days):
            cy = top_y + row_h * (idx + 0.5)
            if idx > 0:
                sep_y = top_y + row_h * idx
                c.create_line(pad_x, sep_y, w - pad_x, sep_y, fill=BORDER_SUBTLE, width=1, tags=("content",))

            # Day label
            c.create_text(
                pad_x,
                cy,
                text=day.day_label,
                anchor="w",
                fill=TEXT_MUTED,
                font=(FONT_FAMILY, 10),
                tags=("content",),
            )

            # Icon + Condition text
            icon_x = w * 0.36
            icon = self._get_weather_icon(day.icon_key, 34)
            c.create_image(icon_x, cy, image=icon, anchor="center", tags=("content",))
            c.create_text(
                icon_x + 28,
                cy,
                text=day.condition,
                anchor="w",
                fill=TEXT_PRIMARY,
                font=(FONT_FAMILY, 10, "bold"),
                tags=("content",),
            )

            # High / Low temperatures
            hi = str(convert_temp_value(day.high_c, t_unit))
            lo = f"/{convert_temp_value(day.low_c, t_unit)}"
            lo_id = c.create_text(
                w - pad_x,
                cy,
                text=lo,
                anchor="e",
                fill=TEXT_MUTED,
                font=(FONT_FAMILY, 10),
                tags=("content",),
            )
            bbox = c.bbox(lo_id)
            hi_x = (bbox[0] - 1) if bbox else (w - pad_x - 24)
            c.create_text(
                hi_x,
                cy,
                text=hi,
                anchor="e",
                fill=TEXT_PRIMARY,
                font=(FONT_FAMILY, 10, "bold"),
                tags=("content",),
            )

    # ------------------------------------------------------------------
    # Page 2: Cities Manager Tab
    # ------------------------------------------------------------------
    def _build_cities_page(self) -> None:
        page = tk.Frame(self.stage, bg=BG_APP)
        self.pages["cities"] = page
        page.grid_columnconfigure(0, weight=60, uniform="ccol")
        page.grid_columnconfigure(1, weight=40, uniform="ccol")
        page.grid_rowconfigure(1, weight=1)

        search_holder = tk.Frame(page, bg=BG_APP)
        search_holder.grid(row=0, column=0, sticky="ew", padx=(0, 18))
        _, self.cities_search_entry, self.cities_status_lbl = self._create_search_bar(
            search_holder, self._add_and_select_city
        )

        self.cities_list_frame = tk.Frame(page, bg=BG_APP)
        self.cities_list_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 18))

        self.city_preview_card = RoundedCanvasCard(
            page,
            radius=16,
            fill=BG_CARD,
            outer_bg=BG_APP,
            on_resize=lambda _w, _h: self._draw_city_preview(),
        )
        self.city_preview_card.grid(row=1, column=1, sticky="nsew")
        self.city_preview_btn = PillButton(
            self.city_preview_card,
            text="Open Weather",
            command=lambda: self._switch_tab("weather"),
            width=124,
            height=30,
            radius=15,
        )

    def _add_and_select_city(self, city_name: str) -> None:
        def worker():
            try:
                report = fetch_weather_report(city_name)
                self._post_ui(lambda rep=report: self._on_city_added(rep))
            except Exception as exc:
                self._post_ui(lambda err=str(exc): messagebox.showerror("City Search", err))

        self.cities_status_lbl.config(text="Searching...")
        threading.Thread(target=worker, daemon=True).start()

    def _on_city_added(self, report: WeatherReport) -> None:
        self.cities_status_lbl.config(text="")
        self.city_cache[report.city.lower()] = report
        self.current_report = report
        saved = self.settings["saved_cities"]
        if not any(c.lower() == report.city.lower() for c in saved):
            saved.insert(0, report.city)
            save_settings(self.settings)
        self._render_cities_list()
        self._draw_city_preview()

    def _refresh_cities_tab(self) -> None:
        self._render_cities_list()
        self._draw_city_preview()
        missing = [c for c in self.settings["saved_cities"] if c.lower() not in self.city_cache]
        if missing:
            def worker():
                for cname in missing:
                    try:
                        rep = fetch_weather_report(cname)
                        self.city_cache[rep.city.lower()] = rep
                        self.city_cache[cname.lower()] = rep
                    except Exception:
                        pass
                self._post_ui(self._render_cities_list)

            threading.Thread(target=worker, daemon=True).start()

    def _render_cities_list(self) -> None:
        for child in self.cities_list_frame.winfo_children():
            child.destroy()

        saved = self.settings["saved_cities"]
        active_name = self.current_report.city.lower() if self.current_report else ""
        t_unit = self.settings["temp_unit"]

        for cname in saved[:6]:
            cached = self.city_cache.get(cname.lower())
            is_selected = (cached and cached.city.lower() == active_name) or (cname.lower() == active_name)
            row_card = RoundedCanvasCard(
                self.cities_list_frame,
                height=82,
                radius=16,
                fill=BG_ELEVATED if is_selected else BG_CARD,
                outer_bg=BG_APP,
                border_color=ACCENT_BLUE if is_selected else None,
                cursor="hand2",
            )
            row_card.pack(fill="x", pady=(0, 12))
            row_card.pack_propagate(False)

            icon_key = cached.icon_key if cached else "sunny"
            icon_img = self._get_weather_icon(icon_key, 48)
            icon_lbl = tk.Label(row_card, image=icon_img, bg=row_card.fill, bd=0, cursor="hand2")
            icon_lbl.image = icon_img
            icon_lbl.pack(side="left", padx=(18, 14))

            info = tk.Frame(row_card, bg=row_card.fill, cursor="hand2")
            info.pack(side="left", fill="y", pady=16)
            title_txt = cached.city if cached else cname
            sub_txt = f"{cached.condition}  •  {cached.timezone_name}" if cached else "Click to load live weather"
            t_lbl = tk.Label(info, text=title_txt, fg=TEXT_PRIMARY, bg=row_card.fill, font=(FONT_FAMILY, 14, "bold"))
            t_lbl.pack(anchor="w")
            s_lbl = tk.Label(info, text=sub_txt, fg=TEXT_MUTED, bg=row_card.fill, font=(FONT_FAMILY, 9))
            s_lbl.pack(anchor="w")

            if len(saved) > 1:
                rm_btn = tk.Label(
                    row_card,
                    text="×",
                    fg=TEXT_MUTED,
                    bg=row_card.fill,
                    font=(FONT_FAMILY, 14, "bold"),
                    cursor="hand2",
                )
                rm_btn.pack(side="right", padx=(4, 16))
                rm_btn.bind("<Button-1>", lambda _e, n=cname: self._remove_saved_city(n))

            temp_txt = format_temp(cached.temp_c, t_unit) if cached else "--°"
            temp_lbl = tk.Label(
                row_card, text=temp_txt, fg=TEXT_PRIMARY, bg=row_card.fill, font=(FONT_FAMILY, 22, "bold")
            )
            temp_lbl.pack(side="right", padx=(8, 10))

            for w in (row_card, icon_lbl, info, t_lbl, s_lbl, temp_lbl):
                w.bind("<Button-1>", lambda _e, n=cname: self._load_city_async(n))
                w.bind("<Double-Button-1>", lambda _e, n=cname: (self._load_city_async(n), self._switch_tab("weather")))

    def _remove_saved_city(self, city_name: str) -> None:
        self.settings["saved_cities"] = [c for c in self.settings["saved_cities"] if c.lower() != city_name.lower()]
        save_settings(self.settings)
        self._render_cities_list()

    def _draw_city_preview(self) -> None:
        c = self.city_preview_card
        c.delete("content")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 40 or h < 40:
            return
        r = self.current_report
        if not r:
            return

        t_unit = self.settings["temp_unit"]
        w_unit = self.settings["wind_unit"]
        c.create_text(w / 2, 34, text=f"{r.city}, {r.country}", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 18, "bold"), tags=("content",))
        c.create_text(w / 2, 58, text=f"Chance of rain: {r.chance_of_rain}%", fill=TEXT_MUTED, font=(FONT_FAMILY, 10), tags=("content",))

        icon = self._get_weather_icon(r.icon_key, 118)
        c.create_image(w / 2, 134, image=icon, tags=("content",))
        c.create_text(w / 2, 214, text=format_temp(r.temp_c, t_unit), fill=TEXT_PRIMARY, font=(FONT_FAMILY, 34, "bold"), tags=("content",))
        c.create_text(w / 2, 250, text=r.condition, fill=TEXT_MUTED, font=(FONT_FAMILY, 11, "bold"), tags=("content",))

        c.create_line(24, 282, w - 24, 282, fill=BORDER_SUBTLE, width=1, tags=("content",))
        stats = [
            ("Real Feel", format_temp(r.feels_like_c, t_unit)),
            ("Wind", format_wind(r.wind_ms, w_unit)),
            ("Humidity", f"{r.humidity}%"),
            ("UV Index", f"{round(r.uv_index)}"),
        ]
        for idx, (lbl, val) in enumerate(stats):
            y = 304 + idx * 42
            c.create_text(28, y, text=lbl, anchor="w", fill=TEXT_MUTED, font=(FONT_FAMILY, 10), tags=("content",))
            c.create_text(w - 28, y, text=val, anchor="e", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 11, "bold"), tags=("content",))

        self.city_preview_btn.place(x=(w - 124) / 2, y=h - 54)

    # ------------------------------------------------------------------
    # Page 3: Map View Tab
    # ------------------------------------------------------------------
    def _build_map_page(self) -> None:
        page = tk.Frame(self.stage, bg=BG_APP)
        self.pages["map"] = page
        page.grid_columnconfigure(0, weight=68, uniform="mcol")
        page.grid_columnconfigure(1, weight=32, uniform="mcol")
        page.grid_rowconfigure(1, weight=1)

        search_holder = tk.Frame(page, bg=BG_APP)
        search_holder.grid(row=0, column=0, sticky="ew", padx=(0, 18))
        _, self.map_search_entry, self.map_status_lbl = self._create_search_bar(search_holder, self._search_map_city)

        self.map_card = RoundedCanvasCard(
            page,
            radius=16,
            fill=BG_CARD,
            outer_bg=BG_APP,
            on_resize=lambda w, h: self._layout_map_card(w, h),
        )
        self.map_card.grid(row=1, column=0, sticky="nsew", padx=(0, 18))

        self.map_zoom_in_btn = PillButton(self.map_card, text="+", command=lambda: self._zoom_map(1.35), width=28, height=24, fill=BG_ELEVATED, hover_fill="#34465e", radius=8)
        self.map_zoom_out_btn = PillButton(self.map_card, text="−", command=lambda: self._zoom_map(1 / 1.35), width=28, height=24, fill=BG_ELEVATED, hover_fill="#34465e", radius=8)
        self.map_center_btn = PillButton(self.map_card, text="Center", command=self._center_map_on_active, width=62, height=24, fill=BG_ELEVATED, hover_fill="#34465e", radius=8)
        self.map_reset_btn = PillButton(self.map_card, text="World", command=self._reset_map_view, width=56, height=24, fill=BG_ELEVATED, hover_fill="#34465e", radius=8)

        self.map_canvas = tk.Canvas(self.map_card, bg=BG_CARD, highlightthickness=0, bd=0, cursor="hand2")
        self.map_canvas.bind("<Configure>", lambda _e: self._draw_map_canvas())
        self.map_canvas.bind("<ButtonPress-1>", self._on_map_press)
        self.map_canvas.bind("<B1-Motion>", self._on_map_drag)
        self.map_canvas.bind("<ButtonRelease-1>", self._on_map_release)
        self.map_canvas.bind("<Motion>", self._on_map_motion)
        self.map_canvas.bind("<Leave>", self._on_map_leave)
        self.map_canvas.bind("<MouseWheel>", self._on_map_wheel)

        self.map_info_card = RoundedCanvasCard(
            page,
            radius=16,
            fill=BG_CARD,
            outer_bg=BG_APP,
            on_resize=lambda _w, _h: self._draw_map_info(),
        )
        self.map_info_card.grid(row=1, column=1, sticky="nsew")
        self.map_open_btn = PillButton(
            self.map_info_card,
            text="Open Weather",
            command=lambda: self._switch_tab("weather"),
            width=126,
            height=30,
            radius=15,
        )

    def _layout_map_card(self, w: int, h: int) -> None:
        self.map_card.delete("content")
        self.map_card.create_text(
            22, 18, text="GLOBAL WEATHER MAP", anchor="nw", fill=TEXT_MUTED, font=(FONT_FAMILY, 9, "bold"), tags=("content",)
        )
        self.map_reset_btn.place(x=w - 72, y=13)
        self.map_center_btn.place(x=w - 140, y=13)
        self.map_zoom_out_btn.place(x=w - 174, y=13)
        self.map_zoom_in_btn.place(x=w - 208, y=13)
        self.map_canvas.place(x=14, y=46, width=max(100, w - 28), height=max(100, h - 60))

    def _render_map_tab(self) -> None:
        w, h = self.map_card.winfo_width(), self.map_card.winfo_height()
        if w >= 80 and h >= 80:
            self._layout_map_card(w, h)
        self._draw_map_canvas()
        self._draw_map_info()
        # Prefetch any saved cities not yet cached so all pins appear smoothly
        missing = [c for c in self.settings["saved_cities"] if c.lower() not in self.city_cache]
        if missing:
            def worker():
                updated = False
                for cname in missing:
                    try:
                        rep = fetch_weather_report(cname)
                        self.city_cache[rep.city.lower()] = rep
                        self.city_cache[cname.lower()] = rep
                        updated = True
                    except Exception:
                        pass
                if updated:
                    self._post_ui(lambda: self.active_tab == "map" and self._draw_map_canvas())

            threading.Thread(target=worker, daemon=True).start()

    def _search_map_city(self, city_name: str) -> None:
        self._map_focus_next = True
        self._load_city_async(city_name)

    def _zoom_map(self, factor: float) -> None:
        self._map_zoom = max(1.0, min(64.0, self._map_zoom * factor))
        if self._map_zoom <= 1.01:
            self._map_zoom = 1.0
            self._map_center_lon = 0.0
            self._map_center_lat = 20.0
        self._draw_map_canvas()

    def _center_map_on_active(self) -> None:
        if not self.current_report:
            return
        self._map_center_lat = self.current_report.lat
        self._map_center_lon = self.current_report.lon
        if self._map_zoom < 6.0:
            self._map_zoom = 8.0
        self._draw_map_canvas()

    def _reset_map_view(self) -> None:
        self._map_zoom = 1.0
        self._map_center_lon = 0.0
        self._map_center_lat = 20.0
        self._draw_map_canvas()

    def _on_map_press(self, event: tk.Event) -> None:
        self._map_drag_start = (event.x, event.y)
        self._map_drag_last = (event.x, event.y)
        self._map_dragged = False

    def _on_map_drag(self, event: tk.Event) -> None:
        if not self._map_drag_last or not self._map_drag_start:
            return
        dx = event.x - self._map_drag_last[0]
        dy = event.y - self._map_drag_last[1]
        self._map_drag_last = (event.x, event.y)
        if abs(event.x - self._map_drag_start[0]) + abs(event.y - self._map_drag_start[1]) > 5:
            self._map_dragged = True
            self.map_canvas.config(cursor="fleur")

        w = max(1, self.map_canvas.winfo_width())
        h = max(1, self.map_canvas.winfo_height())
        new_lat, new_lon = map_xy_to_geo(
            w * 0.5 - dx, h * 0.5 - dy, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
        )
        self._map_center_lat = max(-75.0, min(75.0, new_lat))
        self._map_center_lon = new_lon

        if not self._map_redraw_pending:
            self._map_redraw_pending = True
            self.root.after(16, self._flush_map_redraw)

    def _flush_map_redraw(self) -> None:
        self._map_redraw_pending = False
        self._draw_map_canvas()

    def _on_map_release(self, event: tk.Event) -> None:
        self.map_canvas.config(cursor="hand2")
        was_drag = self._map_dragged
        self._map_drag_start = None
        self._map_drag_last = None
        self._map_dragged = False
        if was_drag:
            self._draw_map_canvas()
            return

        # Check if user clicked a saved city pin
        for px, py, cname in self._map_pin_hits:
            if (event.x - px) ** 2 + (event.y - py) ** 2 <= 16 ** 2:
                self._load_city_async(cname)
                return

        # Otherwise look up weather at clicked lat/lon
        w = self.map_canvas.winfo_width()
        h = self.map_canvas.winfo_height()
        if w > 40 and h > 40:
            lat, lon = map_xy_to_geo(
                event.x, event.y, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
            )
            self._load_coords_async(lat, lon)

    def _on_map_wheel(self, event: tk.Event) -> None:
        w = max(1, self.map_canvas.winfo_width())
        h = max(1, self.map_canvas.winfo_height())
        lat_before, lon_before = map_xy_to_geo(
            event.x, event.y, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
        )
        factor = 1.3 if event.delta > 0 else (1.0 / 1.3)
        new_zoom = max(1.0, min(64.0, self._map_zoom * factor))
        if abs(new_zoom - self._map_zoom) < 0.001:
            return
        self._map_zoom = new_zoom
        if self._map_zoom <= 1.01:
            self._map_zoom = 1.0
            self._map_center_lon = 0.0
            self._map_center_lat = 20.0
        else:
            # Keep coordinate under cursor anchored smoothly
            self._map_center_lon = lon_before
            self._map_center_lat = lat_before
            cur_x, cur_y = geo_to_map_xy(
                lat_before, lon_before, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
            )
            adj_lat, adj_lon = map_xy_to_geo(
                w * 0.5 + (cur_x - event.x),
                h * 0.5 + (cur_y - event.y),
                w,
                h,
                self._map_zoom,
                self._map_center_lon,
                self._map_center_lat,
            )
            self._map_center_lat = max(-75.0, min(75.0, adj_lat))
            self._map_center_lon = adj_lon
        self._draw_map_canvas()

    def _on_map_motion(self, event: tk.Event) -> None:
        w = self.map_canvas.winfo_width()
        h = self.map_canvas.winfo_height()
        if w < 40 or h < 40:
            return
        self._map_cursor_geo = map_xy_to_geo(
            event.x, event.y, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
        )
        hovered = None
        for px, py, cname in self._map_pin_hits:
            if (event.x - px) ** 2 + (event.y - py) ** 2 <= 16 ** 2:
                hovered = cname
                break
        if hovered != self._map_hover_city:
            self._map_hover_city = hovered
            self._draw_map_pins_only()
        else:
            self._update_map_coord_hud()

    def _on_map_leave(self, _event: tk.Event) -> None:
        self._map_cursor_geo = None
        if self._map_hover_city is not None:
            self._map_hover_city = None
            self._draw_map_pins_only()
        else:
            self._update_map_coord_hud()

    def _notify_tiles_ready(self) -> None:
        self._post_ui(self._on_map_tiles_ready)

    def _on_map_tiles_ready(self) -> None:
        self._map_base_key = None
        if self.active_tab == "map":
            self._draw_map_canvas()

    def _draw_map_canvas(self) -> None:
        mc = self.map_canvas
        w, h = mc.winfo_width(), mc.winfo_height()
        if w < 80 or h < 80:
            return

        base_key = (w, h, round(self._map_zoom, 3), round(self._map_center_lon, 3), round(self._map_center_lat, 3))
        if base_key != self._map_base_key:
            self._map_base_key = base_key
            self._map_base_photo = make_world_map_base(
                w,
                h,
                zoom=self._map_zoom,
                center_lon=self._map_center_lon,
                center_lat=self._map_center_lat,
                on_tiles_ready=self._notify_tiles_ready,
            )
            mc.delete("base")
            mc.create_image(0, 0, anchor="nw", image=self._map_base_photo, tags=("base",))
            mc.tag_lower("base")

        self._draw_map_pins_only()

    def _draw_karnataka_overlay(self, w: int, h: int) -> None:
        """Draw ONLY Karnataka inside India with a crisp yellow-and-red boundary line."""
        mc = self.map_canvas
        polys = load_karnataka_polygons()
        if not polys:
            return

        red_w = 5 if self._map_zoom >= 8.0 else 3.5
        yel_w = 2.2 if self._map_zoom >= 8.0 else 1.5
        for ring in polys:
            pts: list[float] = []
            for lon, lat in ring:
                px, py = geo_to_map_xy(lat, lon, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat)
                pts.extend((px, py))
            if len(pts) >= 6:
                # Subtle warm tint inside Karnataka so it stands out inside India
                mc.create_polygon(pts, fill="#3b2c1a", stipple="gray12", outline="", tags=("pins",))
                # Dual Red + Yellow Karnataka flag border line
                mc.create_line(*pts, fill="#ef3340", width=red_w, capstyle="round", joinstyle="round", tags=("pins",))
                mc.create_line(*pts, fill="#ffd400", width=yel_w, capstyle="round", joinstyle="round", tags=("pins",))

        if 2.2 <= self._map_zoom < 22.0:
            ix, iy = geo_to_map_xy(22.5, 79.0, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat)
            if 0 <= ix <= w and 0 <= iy <= h:
                mc.create_text(ix, iy, text="INDIA", fill="#8ea7c7", font=(FONT_FAMILY, 10, "bold"), tags=("pins",))

        if self._map_zoom >= 6.0:
            kx, ky = geo_to_map_xy(14.8, 75.8, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat)
            if 0 <= kx <= w and 0 <= ky <= h:
                mc.create_text(kx + 1, ky + 1, text="KARNATAKA", fill="#2b0c0e", font=(FONT_FAMILY, 9, "bold"), tags=("pins",))
                mc.create_text(kx, ky, text="KARNATAKA", fill="#ffd400", font=(FONT_FAMILY, 9, "bold"), tags=("pins",))

    def _draw_city_pill(
        self,
        px: float,
        py: float,
        label: str,
        placed_boxes: list[tuple[int, int, int, int]],
        active: bool = False,
        hovered: bool = False,
    ) -> None:
        """Render a crisp, high-contrast city label badge without overlap or blur."""
        mc = self.map_canvas
        font = (FONT_FAMILY, 10 if active else 9, "bold")
        tx = px + (14 if active else 10)
        txt_id = mc.create_text(
            tx,
            py,
            text=label,
            anchor="w",
            fill="#ffffff" if (active or hovered) else "#e2eaf4",
            font=font,
            tags=("pins",),
        )
        bbox = mc.bbox(txt_id)
        if not bbox:
            return
        bx1, by1, bx2, by2 = bbox[0] - 6, bbox[1] - 2, bbox[2] + 6, bbox[3] + 2

        if not active and not hovered:
            for ox1, oy1, ox2, oy2 in placed_boxes:
                if not (bx2 < ox1 - 4 or bx1 > ox2 + 4 or by2 < oy1 - 3 or by1 > oy2 + 3):
                    mc.delete(txt_id)
                    return

        placed_boxes.append((bx1, by1, bx2, by2))
        border_col = ACCENT_BLUE if active else (ACCENT_BLUE_HOVER if hovered else "#364a66")
        bg_col = "#0c192b" if active else "#0e1724"
        pill_id = mc.create_rectangle(
            bx1, by1, bx2, by2, fill=bg_col, outline=border_col, width=1.5 if active else 1, tags=("pins",)
        )
        mc.tag_raise(txt_id, pill_id)

    def _draw_map_pins_only(self) -> None:
        mc = self.map_canvas
        mc.delete("pins")
        w, h = mc.winfo_width(), mc.winfo_height()
        if w < 80 or h < 80:
            return

        # 1. Karnataka boundary inside India (Yellow & Red)
        self._draw_karnataka_overlay(w, h)

        r = self.current_report
        t_unit = self.settings["temp_unit"]
        self._map_pin_hits = []
        placed_boxes: list[tuple[int, int, int, int]] = []

        # 2. Active selected city pin (highest priority)
        shown_names: set[str] = set()
        if r:
            shown_names.add(r.city.lower())
            px, py = geo_to_map_xy(
                r.lat, r.lon, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
            )
            if -40 <= px <= w + 40 and -40 <= py <= h + 40:
                self._map_pin_hits.append((px, py, r.city))
                mc.create_oval(px - 18, py - 18, px + 18, py + 18, fill="", outline="#1e5c94", width=2, tags=("pins",))
                mc.create_oval(px - 11, py - 11, px + 11, py + 11, fill="", outline="#2c84d4", width=2, tags=("pins",))
                mc.create_oval(px - 6, py - 6, px + 6, py + 6, fill=ACCENT_BLUE, outline="#ffffff", width=2, tags=("pins",))
                self._draw_city_pill(px, py, f"{r.city} {format_temp(r.temp_c, t_unit)}", placed_boxes, active=True)

        # 3. Cached/saved cities
        seen: dict[str, WeatherReport] = {}
        for rep in self.city_cache.values():
            seen[rep.city.lower()] = rep

        for key, rep in seen.items():
            if key in shown_names:
                continue
            shown_names.add(key)
            px, py = geo_to_map_xy(
                rep.lat, rep.lon, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
            )
            if -30 <= px <= w + 30 and -30 <= py <= h + 30:
                self._map_pin_hits.append((px, py, rep.city))
                is_hov = self._map_hover_city and self._map_hover_city.lower() == rep.city.lower()
                if is_hov:
                    mc.create_oval(px - 12, py - 12, px + 12, py + 12, outline=ACCENT_BLUE_HOVER, width=2, tags=("pins",))
                mc.create_oval(
                    px - 5, py - 5, px + 5, py + 5,
                    fill=ACCENT_BLUE if is_hov else "#ffd400",
                    outline="#ffffff",
                    width=1.5,
                    tags=("pins",),
                )
                self._draw_city_pill(px, py, f"{rep.city} {format_temp(rep.temp_c, t_unit)}", placed_boxes, hovered=bool(is_hov))

        # 4. Crisp reference cities (Karnataka cities when zoomed in; major India cities at medium zoom)
        ref_list: list[tuple[str, float, float]] = []
        if self._map_zoom >= 9.0:
            ref_list.extend(KARNATAKA_CITIES)
        if self._map_zoom >= 3.2:
            ref_list.extend(INDIA_MAJOR_CITIES)

        for cname, clat, clon in ref_list:
            if cname.lower() in shown_names:
                continue
            # Also skip Mysuru if Mysore is already shown from cache
            if cname == "Mysuru" and "mysore" in shown_names:
                continue
            px, py = geo_to_map_xy(
                clat, clon, w, h, self._map_zoom, self._map_center_lon, self._map_center_lat
            )
            if 10 <= px <= w - 40 and 10 <= py <= h - 20:
                self._map_pin_hits.append((px, py, cname))
                is_hov = self._map_hover_city and self._map_hover_city.lower() == cname.lower()
                if is_hov:
                    mc.create_oval(px - 10, py - 10, px + 10, py + 10, outline=ACCENT_BLUE_HOVER, width=2, tags=("pins",))
                mc.create_oval(
                    px - 4, py - 4, px + 4, py + 4,
                    fill=ACCENT_BLUE if is_hov else "#ffd400",
                    outline="#ef3340" if not is_hov else "#ffffff",
                    width=1.5,
                    tags=("pins",),
                )
                self._draw_city_pill(px, py, cname, placed_boxes, hovered=bool(is_hov))

        self._update_map_coord_hud()

    def _update_map_coord_hud(self) -> None:
        mc = self.map_canvas
        mc.delete("hud")
        h = mc.winfo_height()
        if h < 80:
            return
        parts = [f"Zoom {self._map_zoom:.1f}x"]
        if self._map_cursor_geo:
            clat, clon = self._map_cursor_geo
            parts.append(f"Lat {clat:.2f}°  Lon {clon:.2f}°")
        mc.create_text(
            12, h - 10, text="   •   ".join(parts), anchor="sw", fill="#8d9bb0", font=(FONT_FAMILY, 8, "bold"), tags=("hud",)
        )

    def _draw_map_info(self) -> None:
        ic = self.map_info_card
        ic.delete("content")
        iw, ih = ic.winfo_width(), ic.winfo_height()
        if iw < 40 or ih < 40:
            return
        r = self.current_report
        ic.create_text(22, 22, text="LOCATION DETAILS", anchor="nw", fill=TEXT_MUTED, font=(FONT_FAMILY, 9, "bold"), tags=("content",))
        if not r:
            ic.create_text(
                iw / 2,
                ih / 2,
                text="Search a city above or click\nanywhere on the world map",
                fill=TEXT_MUTED,
                font=(FONT_FAMILY, 11),
                justify="center",
                tags=("content",),
            )
            self.map_open_btn.place_forget()
            return
        t_unit = self.settings["temp_unit"]
        rows = [
            ("City", f"{r.city}, {r.country}" if r.country else r.city),
            ("Latitude", f"{r.lat:.4f}°"),
            ("Longitude", f"{r.lon:.4f}°"),
            ("Timezone", r.timezone_name),
            ("Sunrise", r.sunrise_str),
            ("Sunset", r.sunset_str),
            ("Condition", r.condition),
            ("Temperature", format_temp(r.temp_c, t_unit, with_unit=True)),
        ]
        avail_h = max(240, ih - 125)
        step = min(52, avail_h / len(rows))
        for idx, (lbl, val) in enumerate(rows):
            y = 62 + idx * step
            if idx > 0:
                ic.create_line(22, y - step * 0.45, iw - 22, y - step * 0.45, fill=BORDER_SUBTLE, width=1, tags=("content",))
            ic.create_text(22, y, text=lbl, anchor="w", fill=TEXT_MUTED, font=(FONT_FAMILY, 10), tags=("content",))
            ic.create_text(iw - 22, y, text=val, anchor="e", fill=TEXT_PRIMARY, font=(FONT_FAMILY, 10, "bold"), tags=("content",))

        self.map_open_btn.place(x=(iw - 126) / 2, y=ih - 48)

    # ------------------------------------------------------------------
    # Page 4: Settings Tab
    # ------------------------------------------------------------------
    def _build_settings_page(self) -> None:
        page = tk.Frame(self.stage, bg=BG_APP)
        self.pages["settings"] = page
        page.grid_columnconfigure(0, weight=64, uniform="scol")
        page.grid_columnconfigure(1, weight=36, uniform="scol")
        page.grid_rowconfigure(0, weight=1)

        left = tk.Frame(page, bg=BG_APP)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))

        units_card = RoundedCanvasCard(left, height=340, radius=16, fill=BG_CARD, outer_bg=BG_APP)
        units_card.pack(fill="x", pady=(0, 16))
        units_card.pack_propagate(False)

        tk.Label(units_card, text="UNITS", fg=TEXT_MUTED, bg=BG_CARD, font=(FONT_FAMILY, 9, "bold")).pack(
            anchor="w", padx=22, pady=(20, 14)
        )

        self._unit_buttons: dict[str, dict[str, PillButton]] = {}
        self._build_unit_selector(units_card, "TEMPERATURE", "temp_unit", [("Celsius (°C)", "C"), ("Fahrenheit (°F)", "F")])
        self._build_unit_selector(units_card, "WIND SPEED", "wind_unit", [("km/h", "km/h"), ("m/s", "m/s"), ("mph", "mph")])
        self._build_unit_selector(units_card, "PRESSURE", "pressure_unit", [("hPa", "hPa"), ("inHg", "inHg")])

        gen_card = RoundedCanvasCard(left, height=160, radius=16, fill=BG_CARD, outer_bg=BG_APP)
        gen_card.pack(fill="x")
        gen_card.pack_propagate(False)
        tk.Label(gen_card, text="GENERAL", fg=TEXT_MUTED, bg=BG_CARD, font=(FONT_FAMILY, 9, "bold")).pack(
            anchor="w", padx=22, pady=(20, 12)
        )
        row = tk.Frame(gen_card, bg=BG_CARD)
        row.pack(fill="x", padx=22, pady=6)
        tk.Label(row, text="Default Startup City", fg=TEXT_PRIMARY, bg=BG_CARD, font=(FONT_FAMILY, 11, "bold")).pack(side="left")

        self.default_city_entry = tk.Entry(
            row, bg=BG_ELEVATED, fg=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY, relief="flat", width=18, font=(FONT_FAMILY, 11)
        )
        self.default_city_entry.insert(0, self.settings.get("default_city", ""))
        self.default_city_entry.pack(side="left", padx=(20, 12), ipady=4)

        PillButton(row, text="Save", command=self._save_default_city, width=76, height=28).pack(side="left")

        # Right Info Card
        about_card = RoundedCanvasCard(page, radius=16, fill=BG_CARD, outer_bg=BG_APP)
        about_card.grid(row=0, column=1, sticky="nsew")
        about_card.pack_propagate(False)

        tk.Label(about_card, text="WEATHER DASHBOARD", fg=TEXT_MUTED, bg=BG_CARD, font=(FONT_FAMILY, 9, "bold")).pack(
            anchor="w", padx=22, pady=(22, 12)
        )
        tk.Label(
            about_card,
            text="Real-time weather, hourly today's forecast, UV index, air conditions, and 7-day outlook.",
            fg=TEXT_PRIMARY,
            bg=BG_CARD,
            font=(FONT_FAMILY, 11),
            wraplength=300,
            justify="left",
        ).pack(anchor="w", padx=22, pady=(0, 18))

        PillButton(
            about_card,
            text="Refresh Weather",
            command=lambda: self.current_report and self._load_city_async(self.current_report.city),
            width=140,
            height=32,
            radius=16,
        ).pack(anchor="w", padx=22)

    def _build_unit_selector(self, parent: tk.Widget, title: str, setting_key: str, options: list[tuple[str, str]]) -> None:
        tk.Label(parent, text=title, fg=TEXT_MUTED, bg=BG_CARD, font=(FONT_FAMILY, 9, "bold")).pack(
            anchor="w", padx=22, pady=(6, 4)
        )
        bar = tk.Frame(parent, bg=BG_ELEVATED, padx=4, pady=4)
        bar.pack(fill="x", padx=22, pady=(0, 10))
        self._unit_buttons[setting_key] = {}
        for label, val in options:
            btn = PillButton(
                bar,
                text=label,
                command=lambda k=setting_key, v=val: self._set_unit_setting(k, v),
                width=136,
                height=28,
                outer_bg=BG_ELEVATED,
                radius=10,
            )
            btn.pack(side="left", padx=3)
            self._unit_buttons[setting_key][val] = btn

    def _set_unit_setting(self, key: str, value: str) -> None:
        self.settings[key] = value
        save_settings(self.settings)
        self._render_settings_tab()
        self._render_weather_page()

    def _save_default_city(self) -> None:
        val = self.default_city_entry.get().strip()
        self.settings["default_city"] = val
        save_settings(self.settings)
        if val:
            self._load_city_async(val)

    def _render_settings_tab(self) -> None:
        for key, btn_map in self._unit_buttons.items():
            cur = self.settings.get(key)
            for val, btn in btn_map.items():
                if val == cur:
                    btn.set_colors(ACCENT_BLUE, ACCENT_BLUE_HOVER, "#ffffff")
                else:
                    btn.set_colors(BG_ELEVATED, "#334257", TEXT_MUTED)

    # ------------------------------------------------------------------
    # Async Weather Fetching (Thread-Safe UI Queue)
    # ------------------------------------------------------------------
    def _post_ui(self, fn) -> None:
        self._ui_queue.put(fn)

    def _drain_ui_queue(self) -> None:
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                pass
        try:
            self.root.after(30, self._drain_ui_queue)
        except tk.TclError:
            pass

    def _fetch_async(self, fetcher, query_key: str = "") -> None:
        self._request_seq += 1
        req_id = self._request_seq
        self.weather_status_lbl.config(text="Updating...")
        self.map_status_lbl.config(text="Updating...")

        def worker():
            try:
                report = fetcher()
                self._post_ui(lambda rep=report: self._on_weather_loaded(rep, query_key, req_id))
            except Exception as exc:
                self._post_ui(lambda err=str(exc): self._on_weather_error(err, req_id))

        threading.Thread(target=worker, daemon=True).start()

    def _load_city_async(self, city_name: str) -> None:
        cached = self.city_cache.get(city_name.strip().lower())
        if cached:
            self._apply_report(cached)
        self._fetch_async(lambda: fetch_weather_report(city_name), query_key=city_name)

    def _load_coords_async(self, lat: float, lon: float) -> None:
        self._fetch_async(lambda: fetch_weather_by_coords(lat, lon))

    def _apply_report(self, report: WeatherReport) -> None:
        self.current_report = report
        if self.active_tab == "weather":
            self._render_weather_page()
        elif self.active_tab == "cities":
            self._render_cities_list()
            self._draw_city_preview()
        elif self.active_tab == "map":
            if self._map_focus_next:
                self._map_focus_next = False
                self._map_center_lat = report.lat
                self._map_center_lon = report.lon
                self._map_zoom = max(self._map_zoom, 4.0)
                self._draw_map_canvas()
            else:
                self._draw_map_pins_only()
            self._draw_map_info()

    def _on_weather_loaded(self, report: WeatherReport, query_name: str = "", req_id: int | None = None) -> None:
        if req_id is not None and req_id != self._request_seq:
            return
        self.weather_status_lbl.config(text="")
        self.map_status_lbl.config(text="")
        self.city_cache[report.city.lower()] = report
        if query_name:
            self.city_cache[query_name.strip().lower()] = report
        self._apply_report(report)

    def _on_weather_error(self, err: str, req_id: int | None = None) -> None:
        if req_id is not None and req_id != self._request_seq:
            return
        self.weather_status_lbl.config(text="")
        self.map_status_lbl.config(text="")
        messagebox.showerror("Weather App", err)


def main() -> None:
    root = tk.Tk()
    WeatherApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
