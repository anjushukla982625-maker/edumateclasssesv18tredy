# screens/theme.py - shared colors, widgets, the header with a round photo, and animations.
import datetime
import os
import traceback
import requests
import threading as _threading
import time as _time
import flet as ft
from config import APP_VERSION, APP_BUILD, YOUTUBE_CHANNEL_URL
from services.version import check_for_update

BG = ft.Colors.SURFACE
CARD = ft.Colors.SURFACE
FIELD = ft.Colors.SURFACE_CONTAINER_HIGHEST
ACCENT = ft.Colors.PRIMARY
TEXT = ft.Colors.ON_SURFACE
MUTED = ft.Colors.ON_SURFACE_VARIANT
BORDER = ft.Colors.OUTLINE_VARIANT
RED = ft.Colors.ERROR


# One colour per hour: cool nights, warm mornings, fresh midday, sunset evenings.
HOUR_COLORS = [
    "#312e81", "#3730a3", "#4338ca", "#4c1d95", "#7e22ce", "#be185d",   # 0-5
    "#c2410c", "#ea580c", "#d97706", "#b45309", "#a16207", "#4d7c0f",   # 6-11
    "#15803d", "#047857", "#0f766e", "#0e7490", "#0369a1", "#c2410c",   # 12-17
    "#dc2626", "#be123c", "#9d174d", "#6d28d9", "#1d4ed8", "#1e40af",   # 18-23
]


def hour_color():
    return HOUR_COLORS[datetime.datetime.now().hour]


def current_bg():
    return BG


BANNER_FILE = "banner.png"
HAS_BANNER = os.path.exists(os.path.join("assets", BANNER_FILE))

PENDING = []   # boxes waiting to slide in after a section is shown


def avatar_widget(url, size=48):
    """Round photo. Shows the picture if there is one, otherwise a person icon."""
    if url:
        content = ft.Image(src=url, width=size, height=size, fit=ft.ImageFit.COVER)
    else:
        content = ft.Icon(ft.Icons.PERSON, color="white", size=size * 0.6)
    return ft.Container(
        content=content,
        width=size,
        height=size,
        border_radius=size / 2,
        bgcolor="#1e40af",
        alignment=ft.alignment.center,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )


def header(title, subtitle, on_logout=None, avatar_url=None):
    """Top bar with the user's photo, name, and logout."""
    right = []
    if on_logout:
        right.append(ft.IconButton(icon=ft.Icons.LOGOUT, icon_color="white",
                                   tooltip="Logout", on_click=on_logout))

    right.insert(0, ft.IconButton(icon=ft.Icons.SETTINGS, icon_color="white", tooltip="App info and settings",
                                  on_click=lambda e: app_info(e.page, subtitle)))

    if HAS_BANNER:
        background = {"image": ft.DecorationImage(src=BANNER_FILE, fit=ft.ImageFit.COVER)}
    else:
        background = {"gradient": ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[hour_color(), "#1e1b4b"],
        )}

    return ft.Container(
        content=ft.Row(
            [
                ft.Row([
                    avatar_widget(avatar_url, 48),
                    ft.Column([
                        ft.Text(title, size=20, weight=ft.FontWeight.BOLD, color="white"),
                        ft.Text(subtitle, size=13, color="#dbeafe"),
                    ], spacing=0),
                ]),
                ft.Row(right),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        padding=ft.padding.symmetric(horizontal=16, vertical=14),
        border_radius=14,
        shadow=ft.BoxShadow(blur_radius=10, color="#55000000"),
        **background,
    )


def card(*controls):
    """A rounded panel that groups related controls. Full width on phones, capped on tablets."""
    return ft.Container(
        content=ft.Column(list(controls), spacing=10,
                          horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        padding=16,
        bgcolor=CARD,
        border_radius=14,
        border=ft.border.all(1, BORDER),
        shadow=ft.BoxShadow(blur_radius=8, color="#26000000", offset=ft.Offset(0, 2)),
    )


def section_title(text):
    return ft.Row([
        ft.Container(width=4, height=18, bgcolor=ACCENT, border_radius=2),
        ft.Text(text, size=17, weight=ft.FontWeight.W_600, color=TEXT, expand=True),
    ], spacing=10)


def field(label, **kwargs):
    kwargs.pop("width", None)   # fields fill the card width instead of a fixed size
    return ft.TextField(
        label=label,
        border_radius=10,
        bgcolor=FIELD,
        color=TEXT,
        border_color=BORDER,
        focused_border_color=ACCENT,
        cursor_color=ACCENT,
        label_style=ft.TextStyle(color=MUTED),
        **kwargs,
    )


def _once(handler):
    """Ignores extra taps and dims the button while its action is still running."""
    lock = _threading.Lock()

    def run(e):
        if not lock.acquire(blocking=False):
            return
        try:
            e.control.opacity = 0.5
            e.control.update()
            spinner = ft.ProgressBar(top=0, left=0, right=0)
            target = e.page
            target.overlay.append(spinner)
            target.update()
            try:
                handler(e)
            except Exception as ex:
                traceback.print_exc()
                target.open(ft.SnackBar(ft.Text(friendly(ex))))
            finally:
                target.overlay.remove(spinner)
                target.update()
        finally:
            lock.release()
            e.control.opacity = 1
            try:
                e.control.update()
            except Exception:
                pass        # the screen changed and the button is gone
    return run


def primary_button(text, on_click, icon=None, color=ACCENT):
    on_click = _once(on_click)
    return ft.ElevatedButton(
        text,
        icon=icon,
        on_click=on_click,
        bgcolor=color,
        color=ft.Colors.ON_PRIMARY,
        elevation=0,
        height=48,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12),
                             padding=ft.padding.symmetric(horizontal=20, vertical=12)),
    )


def link_button(text, on_click):
    return ft.TextButton(text, on_click=on_click, style=ft.ButtonStyle(color=MUTED))


def section_nav(options, on_pick, selected=None):
    """Horizontal tab bar with icons. Swipe sideways when there are many sections."""
    tabs = []
    for label, icon in options:
        active = label == selected
        tabs.append(ft.Container(
            content=ft.Row(
                [ft.Icon(icon, size=16, color="white" if active else TEXT),
                 ft.Text(label, size=14, weight=ft.FontWeight.W_600, color="white" if active else TEXT)],
                spacing=6, tight=True,
            ),
            padding=ft.padding.symmetric(horizontal=14, vertical=10),
            border_radius=20,
            bgcolor=ACCENT if active else CARD,
            border=ft.border.all(1, ACCENT if active else BORDER),
            ink=True,
            on_click=lambda e, l=label: on_pick(l),
        ))
    return ft.Row(tabs, scroll=ft.ScrollMode.AUTO, spacing=8)


def card_grid():
    """Cards stack top to bottom and fill the screen width on phones."""
    return ft.Column(spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


# ---------- Animations ----------
def anim_box(content, dx=0, dy=0, opacity=1.0, duration=600):
    """Wraps a control so it can slide (offset) and fade (opacity) smoothly."""
    return ft.Container(
        content=content,
        offset=ft.Offset(dx, dy),
        opacity=opacity,
        animate_offset=ft.Animation(duration, ft.AnimationCurve.EASE_OUT),
        animate_opacity=ft.Animation(duration, ft.AnimationCurve.EASE_OUT),
    )


def reveal(box, dx=0, dy=0, opacity=1.0):
    """Returns a function that moves a box to its final place."""
    def run():
        box.offset = ft.Offset(dx, dy)
        box.opacity = opacity
    return run


def play(page, steps):
    """steps: list of (delay_seconds, function). Runs in the background."""
    def run():
        for delay, fn in steps:
            _time.sleep(delay)
            fn()
            page.update()
    _threading.Thread(target=run, daemon=True).start()


def flush_reveals(page, gap=0.15):
    """Slides in every box queued in PENDING, one after another."""
    boxes = PENDING[:]
    PENDING.clear()
    if boxes:
        play(page, [(0.05 if i == 0 else gap, reveal(b)) for i, b in enumerate(boxes)])

def empty_state(text, icon=ft.Icons.INBOX):
    """A friendly placeholder for a list with nothing in it."""
    return ft.Container(
        content=ft.Column(
            [ft.Container(ft.Icon(icon, size=34, color=ACCENT), bgcolor=FIELD,
                          width=68, height=68, border_radius=34, alignment=ft.alignment.center),
             ft.Text(text, color=MUTED, text_align=ft.TextAlign.CENTER)],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
        alignment=ft.alignment.center,
        padding=ft.padding.symmetric(vertical=22, horizontal=12),
    )


def apply_theme(page, mode=None):
    """Light by default. The choice is remembered on this device."""
    if mode:
        page.client_storage.set("theme", mode)
    else:
        mode = page.client_storage.get("theme") or "light"
    page.theme = ft.Theme(color_scheme_seed=hour_color())
    page.dark_theme = ft.Theme(color_scheme_seed=hour_color())
    page.theme_mode = ft.ThemeMode.DARK if mode == "dark" else ft.ThemeMode.LIGHT
    page.bgcolor = BG


def app_info(page, role):
    note = ft.Text("", color=MUTED)

    def toggle(e):
        apply_theme(page, "dark" if e.control.value else "light")
        page.update()

    def check(e):
        info = check_for_update()
        if info is None:
            note.value = "Could not check. Try again when online."
        elif info["available"]:
            note.value = f"Version {info['latest_version']} is available."
            page.launch_url(info["download_url"])
        else:
            note.value = "You have the latest version."
        page.update()

    def copy(e):
        page.set_clipboard(f"App {APP_VERSION} (build {APP_BUILD}), {role}")
        note.value = "Copied. Send it to your institute with a description of the problem."
        page.update()

    dlg = ft.AlertDialog(
        title=ft.Text("App info and support"),
        content=ft.Column([
            ft.Text(f"Version {APP_VERSION} (build {APP_BUILD})"),
            ft.Switch(label="Dark mode", value=page.theme_mode == ft.ThemeMode.DARK, on_change=toggle),
            ft.OutlinedButton("Check for updates", on_click=check),
            ft.OutlinedButton("Report an issue: copy app details", on_click=copy),
            ft.Text("Privacy and AI grading", weight=ft.FontWeight.BOLD),
            ft.Text("Records are kept on the institute's server with access by role. Short answers may be "
                    "checked by Google's Gemini AI, and Google may use and review what is sent. A teacher can "
                    "change any AI mark. Tests record when you leave the test screen.", size=13),
            ft.TextButton("Developed by Airweight Apps", on_click=lambda e: page.launch_url(YOUTUBE_CHANNEL_URL)),
            note,
        ], tight=True, scroll=ft.ScrollMode.AUTO, spacing=10),
        actions=[ft.TextButton("Close", on_click=lambda e: page.close(dlg))],
    )
    page.open(dlg)


def retry_card(message, on_retry):
    return card(
        ft.Row([ft.Icon(ft.Icons.WIFI_OFF, color=RED), ft.Text(message, color=TEXT, expand=True)]),
        ft.OutlinedButton("Retry", icon=ft.Icons.REFRESH, on_click=lambda e: on_retry()),
    )


def friendly(ex):
    if isinstance(ex, (requests.ConnectionError, requests.Timeout)):
        return "No internet connection. Check it and try again."
    return "Something went wrong. Please try again."

