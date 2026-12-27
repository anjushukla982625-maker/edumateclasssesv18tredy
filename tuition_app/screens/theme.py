# screens/theme.py - shared colors, widgets, the header with a round photo, and animations.
import datetime
import os
import threading as _threading
import time as _time
import flet as ft

BG = "#1d2566"
CARD = "#263079"
FIELD = "#1b2360"
ACCENT = "#14c25e"
TEXT = "#ffffff"
MUTED = "#b8c0e6"
BORDER = "#3a4696"
RED = "#ff6b6b"


def current_bg():
    """Background color for the phone's clock: morning blue, afternoon indigo, evening plum, night navy."""
    hour = datetime.datetime.now().hour
    if 5 <= hour < 12:
        return "#1e3a5f"
    if 12 <= hour < 17:
        return BG
    if 17 <= hour < 20:
        return "#3b1f4a"
    return "#0f1433"

BANNER_FILE = "banner.png"
HAS_BANNER = os.path.exists(os.path.join("assets", BANNER_FILE))

PENDING = []   # boxes waiting to slide in after a section is shown


def avatar_widget(url, size=48):
    """Round photo. Shows the picture if there is one, otherwise a person icon."""
    if url:
        content = ft.Image(src=url, width=size, height=size, fit=ft.ImageFit.COVER)
    else:
        content = ft.Icon(ft.Icons.PERSON, color=TEXT, size=size * 0.6)
    return ft.Container(
        content=content,
        width=size,
        height=size,
        border_radius=size / 2,
        bgcolor="#2a3a8c",
        alignment=ft.alignment.center,
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
    )


def header(title, subtitle, on_logout=None, avatar_url=None):
    """Top bar with the user's photo, name, and logout."""
    right = []
    if on_logout:
        right.append(ft.IconButton(icon=ft.Icons.LOGOUT, icon_color=TEXT,
                                   tooltip="Logout", on_click=on_logout))

    if HAS_BANNER:
        background = {"image": ft.DecorationImage(src=BANNER_FILE, fit=ft.ImageFit.COVER)}
    else:
        background = {"gradient": ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=["#3a4fd6", "#1a8fb0"],
        )}

    return ft.Container(
        content=ft.Row(
            [
                ft.Row([
                    avatar_widget(avatar_url, 48),
                    ft.Column([
                        ft.Text(title, size=20, weight=ft.FontWeight.BOLD, color=TEXT),
                        ft.Text(subtitle, size=13, color=MUTED),
                    ], spacing=0),
                ]),
                ft.Row(right),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        padding=ft.padding.symmetric(horizontal=16, vertical=14),
        border_radius=16,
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
        border_radius=16,
        border=ft.border.all(1, BORDER),
        shadow=ft.BoxShadow(blur_radius=14, color="#40000000", offset=ft.Offset(0, 4)),
    )


def section_title(text):
    return ft.Text(text, size=18, weight=ft.FontWeight.BOLD, color=TEXT)


def field(label, **kwargs):
    kwargs.pop("width", None)   # fields fill the card width instead of a fixed size
    return ft.TextField(
        label=label,
        border_radius=12,
        bgcolor=FIELD,
        color=TEXT,
        border_color=MUTED,
        focused_border_color=ACCENT,
        cursor_color=ACCENT,
        label_style=ft.TextStyle(color=MUTED),
        **kwargs,
    )


def primary_button(text, on_click, icon=None, color=ACCENT):
    return ft.ElevatedButton(
        text,
        icon=icon,
        on_click=on_click,
        bgcolor=color,
        color="white",
        elevation=2,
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
                [ft.Icon(icon, size=16, color=TEXT),
                 ft.Text(label, size=14, weight=ft.FontWeight.W_600, color=TEXT)],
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
