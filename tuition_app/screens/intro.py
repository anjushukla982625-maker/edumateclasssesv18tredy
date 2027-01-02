# screens/intro.py - welcome animation after login.
import flet as ft
from screens.theme import current_bg, TEXT, MUTED, ACCENT, anim_box, reveal, play


def welcome_view(page, session, on_done):
    page.clean()
    page.bgcolor = current_bg()

    role = session.get("role")
    if role == "student":
        info_text = f"Class: {session.get('class_name') or 'Not set yet'}"
    elif role == "teacher":
        info_text = "Teacher"
    elif role == "driver":
        info_text = "Driver"
    else:
        info_text = ""

    display_name = (
        (session.get("name") or "").strip()
        or (session.get("full_name") or "").strip()
        or (session.get("email") or "").split("@")[0]
        or "Student"
    )

    # The user's photo slides up first, then the welcome text.
    from screens.theme import avatar_widget
    from screens.student import _avatar_url
    avatar_box = anim_box(avatar_widget(_avatar_url(session), 96), dy=0.5, opacity=0)
    hello = anim_box(ft.Text("Welcome back", size=16, color=ACCENT), opacity=0)
    name_box = anim_box(
        ft.Text(display_name, size=34, weight=ft.FontWeight.BOLD, color=TEXT,
                text_align=ft.TextAlign.CENTER),
        dy=0.9,
    )
    info_box = anim_box(ft.Text(info_text, size=18, color=MUTED), opacity=0)

    page.add(ft.Container(
        content=ft.Column([avatar_box, hello, name_box, info_box],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
        alignment=ft.alignment.center,
        padding=ft.padding.only(top=30),
    ))
    page.update()

    play(page, [
        (0.1, reveal(avatar_box, opacity=1.0)),
        (0.3, reveal(name_box)),
        (0.5, reveal(hello, opacity=1.0)),
        (0.5, reveal(info_box, opacity=1.0)),
        (1.8, on_done),
    ])