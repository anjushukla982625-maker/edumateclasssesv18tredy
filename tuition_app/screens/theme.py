# screens/theme.py - shared colors, widgets, the header with a round photo, and animations.
import threading
import time
import os
import traceback
import requests
import threading as _threading
import time as _time
import flet as ft
from urllib.parse import quote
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
SUCCESS = "#15803d"
WARNING_BG = "#fef3c7"
WARNING_TEXT = "#92400e"

# Brand colours used for the header and the app's seed colour.
BRAND = "#1e3a8a"        # deep navy blue
BRAND_DARK = "#172554"   # darker navy for the header gradient
HEADER_TEXT = "#ffffff"
HEADER_SUBTEXT = "#bfdbfe"


def brand_color():
    return BRAND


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
        content = ft.Icon(ft.Icons.PERSON, color=HEADER_TEXT, size=size * 0.6)
    return ft.Container(
        content=content,
        width=size,
        height=size,
        border_radius=size / 2,
        bgcolor=BRAND,
        alignment=ft.alignment.center,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )


def header(title, subtitle, on_logout=None, avatar_url=None):
    """Top bar with the user's photo, name, and logout."""
    right = []
    if on_logout:
        right.append(ft.IconButton(icon=ft.Icons.LOGOUT, icon_color=HEADER_TEXT,
                                   tooltip="Logout", on_click=on_logout))

    right.insert(0, ft.IconButton(icon=ft.Icons.SETTINGS, icon_color=HEADER_TEXT, tooltip="App info and settings",
                                  on_click=lambda e: app_info(e.page, subtitle)))

    if HAS_BANNER:
        background = {"image": ft.DecorationImage(src=BANNER_FILE, fit=ft.ImageFit.COVER)}
    else:
        background = {"gradient": ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[BRAND, BRAND_DARK],
        )}

    return ft.Container(
        content=ft.Row(
            [
                ft.Row([
                    avatar_widget(avatar_url, 40),
                    ft.Column([
                        ft.Text(title, size=17, weight=ft.FontWeight.W_600, color=HEADER_TEXT),
                        ft.Text(subtitle, size=12, color=HEADER_SUBTEXT),
                    ], spacing=0),
                ]),
                ft.Row(right),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        padding=ft.padding.symmetric(horizontal=16, vertical=14),
        border_radius=14,
        shadow=ft.BoxShadow(blur_radius=12, color="#33000000", offset=ft.Offset(0, 2)),
        **background,
    )


def card(*controls):
    """A rounded panel that groups related controls. Full width on phones, capped on tablets."""
    return ft.Container(
        content=ft.Column(list(controls), spacing=10,
                          horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
        padding=18,
        bgcolor=CARD,
        border_radius=12,
        border=ft.border.all(1, BORDER),
        shadow=ft.BoxShadow(blur_radius=4, color="#0f000000", offset=ft.Offset(0, 1)),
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
    """Ignores extra taps while the action runs, and greys the button out.
    It does not touch the page overlay, so nothing can be left on top of the screen."""
    lock = _threading.Lock()

    def run(e):
        if not lock.acquire(blocking=False):
            return
        btn = e.control
        try:
            # Press animation: shrink, then spring back.
            btn.animate_scale = ft.Animation(120, ft.AnimationCurve.EASE_OUT)
            btn.scale = 0.94
            btn.update()
            _time.sleep(0.12)
            btn.scale = 1
            btn.disabled = True
            btn.opacity = 0.6
            btn.update()
            try:
                handler(e)
            except Exception as ex:
                traceback.print_exc()
                toast(e.page, friendly(ex), ok=False)
        finally:
            btn.disabled = False
            btn.opacity = 1
            try:
                btn.update()
            except Exception:
                pass
            lock.release()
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
        height=44,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10),
                             padding=ft.padding.symmetric(horizontal=18, vertical=10),
                             overlay_color=ft.Colors.with_opacity(0.25, ft.Colors.ON_PRIMARY)),
    )


def block_button(text, on_click):
    """A full-width button drawn as one clickable box, so a tap on the words counts too."""
    return ft.Container(
        content=ft.Text(text, color=ft.Colors.ON_PRIMARY, weight=ft.FontWeight.W_600),
        alignment=ft.alignment.center,
        height=44,
        border_radius=10,
        bgcolor=ACCENT,
        ink=True,
        on_click=_once(on_click),
    )


def link_button(text, on_click):
    return ft.TextButton(text, on_click=on_click, style=ft.ButtonStyle(color=MUTED))


def section_nav(options, on_pick, selected=None):
    """Clean tab bar: icon and label, with a thin underline under the active tab."""
    tabs = []
    for label, icon in options:
        active = label == selected
        color = ACCENT if active else MUTED
        tabs.append(ft.Container(
            content=ft.Column(
                [ft.Row([ft.Icon(icon, size=18, color=color),
                         ft.Text(label, size=14, weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_400,
                                 color=TEXT if active else MUTED)],
                        spacing=6, tight=True),
                 ft.Container(height=3, width=28 if active else 0, bgcolor=ACCENT, border_radius=3,
                              animate=ft.Animation(220, ft.AnimationCurve.EASE_OUT))],
                spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True),
            padding=ft.padding.only(left=10, right=10, top=8, bottom=4),
            ink=True,
            border_radius=8,
            on_click=lambda e, l=label: on_pick(l),
        ))
    return ft.Container(
        content=ft.Row(tabs, scroll=ft.ScrollMode.AUTO, spacing=2),
        border=ft.border.only(bottom=ft.BorderSide(1, BORDER)),
        padding=ft.padding.only(bottom=2),
    )

def card_grid():
    """Cards stack top to bottom and fill the screen width on phones. Fades in when a section opens."""
    return ft.Column(spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                     animate_opacity=ft.Animation(260, ft.AnimationCurve.EASE_OUT))


def reveal_body(page, body, delay=0.03):
    """Fades a section in after its content is ready."""
    body.opacity = 0
    page.update()

    def run():
        time.sleep(delay)
        body.opacity = 1
        try:
            page.update()
        except Exception:
            pass

    threading.Thread(target=run, daemon=True).start()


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
    page.theme = ft.Theme(color_scheme_seed=BRAND)
    page.dark_theme = ft.Theme(color_scheme_seed=BRAND)
    page.theme_mode = ft.ThemeMode.DARK if mode == "dark" else ft.ThemeMode.LIGHT
    page.bgcolor = BG


SUPPORT_EMAIL = "aradhyshuklapro@gmail.com"
SUPPORT_PHONE = "9826259920"
SUPPORT_DIAL = "+91" + SUPPORT_PHONE


def app_info(page, role):
    note = ft.Text("", color=MUTED)

    def details_text():
        return (f"App version: {APP_VERSION} (build {APP_BUILD})\n"
                f"Role: {role}\n"
                f"Device: {page.platform}")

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
        page.set_clipboard(details_text())
        note.value = "Copied. Paste it into your message along with what went wrong."
        page.update()

    def email_bug(e):
        subject = f"Bug report: D2 Learning Hub {APP_VERSION}"
        body = (f"What happened:\n\n\nWhat you expected:\n\n\n"
                f"---\n{details_text()}")
        page.launch_url(f"mailto:{SUPPORT_EMAIL}?subject={quote(subject)}&body={quote(body)}")

    dlg = ft.AlertDialog(
        title=ft.Text("App info and support"),
        content=ft.Column([
            ft.Text(f"Version {APP_VERSION} (build {APP_BUILD})"),
            ft.Switch(label="Dark mode", value=page.theme_mode == ft.ThemeMode.DARK, on_change=toggle),
            ft.OutlinedButton("Check for updates", on_click=check),
            ft.Text("Found a problem?", weight=ft.FontWeight.BOLD),
            ft.Text("Tap Email bug report and describe what happened. Or call us.", size=13, color=MUTED),
            ft.FilledButton("Email bug report", icon=ft.Icons.MAIL, on_click=email_bug),
            ft.OutlinedButton(f"Call {SUPPORT_PHONE}", icon=ft.Icons.CALL,
                              on_click=lambda e: page.launch_url(f"tel:{SUPPORT_DIAL}")),
            ft.OutlinedButton("Copy app details", icon=ft.Icons.COPY, on_click=copy),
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




def toast(page, text, ok=True):
    """Short message at the bottom of the screen: green for success, red for a problem."""
    page.open(ft.SnackBar(
        content=ft.Text(text, color="#ffffff"),
        bgcolor=SUCCESS if ok else "#b91c1c",
        duration=3000,
    ))


def confirm(page, title, message, on_yes, yes_text="Delete"):
    """Asks before anything is deleted. Nothing happens unless the user taps the confirm button."""
    def close():
        page.close(dlg)

    def yes(e):
        close()
        on_yes()

    dlg = ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Text(message),
        actions=[
            ft.TextButton("Cancel", on_click=lambda e: close()),
            ft.ElevatedButton(yes_text, on_click=yes, bgcolor="#b91c1c", color="#ffffff", elevation=0),
        ],
    )
    page.open(dlg)


def loading(text="Loading...", color=None):
    """Spinner shown while a list loads, so the screen never looks blank."""
    return ft.Container(
        content=ft.Column(
            [ft.ProgressRing(width=28, height=28, color=ACCENT),
             ft.Text(text, color=color or MUTED)],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        padding=ft.padding.symmetric(vertical=24), alignment=ft.alignment.center)
