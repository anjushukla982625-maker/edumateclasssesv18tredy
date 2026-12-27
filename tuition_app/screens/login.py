# screens/login.py - animated login: logo slides up, buttons slide in from the side.
import flet as ft
from config import YOUTUBE_CHANNEL_URL
from services import auth, settings
from screens.theme import (current_bg, BG, TEXT, MUTED, RED, card, field, primary_button, link_button,
                           anim_box, reveal, play)

ROLE_BUTTONS = [
    ("TEACHER", "teacher", "#06a94d", "#14c25e"),
    ("STUDENT", "student", "#e8a80c", "#f2c12a"),
    ("DRIVER", "driver", "#e05a00", "#ff7a00"),
]


def _pill(label, start, end, on_click):
    return ft.Container(
        content=ft.Text(label, weight=ft.FontWeight.BOLD, color="white", size=15),
        alignment=ft.alignment.center,
        height=56,
        border_radius=28,
        gradient=ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[start, end],
        ),
        shadow=ft.BoxShadow(blur_radius=8, color="#66000000"),
        ink=True,
        on_click=on_click,
    )


def login_view(page, on_success):
    page.clean()
    page.bgcolor = current_bg()

    info = settings.get_settings()
    page.title = info["app_name"]

    if info["logo_url"]:
        logo_image = ft.Image(src=info["logo_url"], width=150, height=150, fit=ft.ImageFit.CONTAIN)
    else:
        logo_image = ft.Image(src="logo.png", width=150, height=150, fit=ft.ImageFit.CONTAIN)

    logo = ft.Column(
        [
            logo_image,
            ft.Text(info["app_name"], size=30, weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text("Choose how you want to log in", size=14, color=MUTED),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=6,
    )
    logo_box = anim_box(logo, dy=0.9)   # starts low, slides up

    buttons = [
        _pill(label, start, end,
              lambda e, lbl=label, role=role: open_form(page, lbl, role, on_success))
        for label, role, start, end in ROLE_BUTTONS
    ]
    pill_boxes = [anim_box(b, dx=-1.5) for b in buttons]   # start off the left edge

    page.add(
        ft.Row(
            [logo_box],
            alignment=ft.MainAxisAlignment.CENTER,
        ),
        ft.Row(
            [ft.Container(content=ft.Column(pill_boxes, spacing=14,
                          horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                          expand=True)],
            alignment=ft.MainAxisAlignment.CENTER,
        ),
    )
    page.add(ft.Row(
        [ft.TextButton(
            "Subscribe to dev's channel",
            icon=ft.Icons.PLAY_CIRCLE_OUTLINE,
            on_click=lambda e: page.launch_url(YOUTUBE_CHANNEL_URL),
            style=ft.ButtonStyle(color=MUTED),
        )],
        alignment=ft.MainAxisAlignment.CENTER,
    ))
    page.update()

    steps = [(0.2, reveal(logo_box))] + [(0.35, reveal(b)) for b in pill_boxes]
    play(page, steps)


def open_form(page, label, expected_role, on_success):
    page.clean()
    page.bgcolor = current_bg()

    email = field("Email", keyboard_type=ft.KeyboardType.EMAIL)
    password = field("Password", password=True, can_reveal_password=True)
    msg = ft.Text(color=RED)

    def do_login(e):
        try:
            session = auth.login(email.value.strip(), password.value)
        except Exception as ex:
            msg.value = str(ex)
            page.update()
            return
        if session["role"] != expected_role:
            msg.value = f"This account is not a {label.title()} account."
            page.update()
            return
        on_success(session)

    def forgot(e):
        if not email.value:
            msg.value = "Type your email first."
        else:
            auth.send_password_reset(email.value.strip())
            msg.value = "If this email exists, a reset link was sent."
        page.update()

    form = card(
        ft.Text(label.title(), size=24, weight=ft.FontWeight.BOLD, color=TEXT),
        email,
        password,
        primary_button("Login", do_login),
        link_button("Forgot password?", forgot),
        link_button("Back", lambda e: login_view(page, on_success)),
        msg,
    )
    page.add(ft.Row([ft.Container(content=form, expand=True)], alignment=ft.MainAxisAlignment.CENTER))
    page.update()