# screens/theme.py - shared colors and small styled widgets so every screen looks the same.
# If assets/banner.png exists, the top bar uses it as a picture background.
import os
import flet as ft

BG = "#1d2566"
CARD = "#263079"
FIELD = "#1b2360"
ACCENT = "#14c25e"
TEXT = "#ffffff"
MUTED = "#b8c0e6"
RED = "#ff6b6b"

BANNER_FILE = "banner.png"
HAS_BANNER = os.path.exists(os.path.join("assets", BANNER_FILE))


def header(title, subtitle, on_logout=None, avatar_url=None):
    """Top bar with a banner picture (if assets/banner.png exists), the user's picture, and logout."""
    if avatar_url:
        avatar = ft.CircleAvatar(foreground_image_src=avatar_url, radius=24)
    else:
        avatar = ft.CircleAvatar(content=ft.Icon(ft.Icons.PERSON, color=TEXT),
                                 radius=24, bgcolor="#2a3a8c")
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
                ft.Container(
                    content=ft.Row([
                        avatar,
                        ft.Column([
                            ft.Text(title, size=20, weight=ft.FontWeight.BOLD, color=TEXT),
                            ft.Text(subtitle, size=13, color=MUTED),
                        ], spacing=0),
                    ]),
                    bgcolor="#66000000" if HAS_BANNER else None,
                    border_radius=12,
                    padding=ft.padding.symmetric(horizontal=10, vertical=6),
                ),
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
    """A rounded panel that groups related controls."""
    return ft.Container(
        content=ft.Column(list(controls), spacing=8),
        width=460,
        padding=18,
        bgcolor=CARD,
        border_radius=16,
        shadow=ft.BoxShadow(blur_radius=10, color="#55000000"),
    )


def section_title(text):
    return ft.Text(text, size=18, weight=ft.FontWeight.BOLD, color=TEXT)


def field(label, **kwargs):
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
        height=46,
        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
    )


def link_button(text, on_click):
    return ft.TextButton(text, on_click=on_click, style=ft.ButtonStyle(color=MUTED))


def section_nav(options, on_pick, selected=None):
    """Row of section buttons. options is a list of (label, icon)."""
    buttons = []
    for label, icon in options:
        active = label == selected
        buttons.append(ft.ElevatedButton(
            label,
            icon=icon,
            on_click=lambda e, l=label: on_pick(l),
            bgcolor=ACCENT if active else CARD,
            color="white",
            height=42,
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=12)),
        ))
    return ft.Row(buttons, wrap=True, spacing=8, run_spacing=8)


def card_grid():
    """Cards flow side by side on wide screens and stack on phones."""
    return ft.Row(wrap=True, spacing=14, run_spacing=14,
                  vertical_alignment=ft.CrossAxisAlignment.START)


# ---------- Animations ----------
import threading as _threading
import time as _time

PENDING = []   # boxes waiting to slide in after a section is shown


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
    """steps: list of (delay_seconds, function). Runs in the background so the screen keeps working."""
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
