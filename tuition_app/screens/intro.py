# screens/intro.py - welcome animation after login.
# Students see their class. Teachers and drivers see their role instead.
import flet as ft
from screens.theme import BG, TEXT, MUTED, ACCENT, anim_box, reveal, play


def welcome_view(page, session, on_done):
    page.clean()
    page.bgcolor = BG

    role = session.get("role")
    if role == "student":
        class_name = session.get("class_name") or "Not set yet"
        info_text = f"Class: {class_name}"
    elif role == "teacher":
        info_text = "Teacher"
    elif role == "driver":
        info_text = "Driver"
    else:
        info_text = ""

    hello = anim_box(ft.Text("Welcome back", size=16, color=ACCENT), opacity=0)
    name_box = anim_box(
        ft.Text(session["name"], size=34, weight=ft.FontWeight.BOLD, color=TEXT,
                text_align=ft.TextAlign.CENTER),
        dy=0.9,
    )
    info_box = anim_box(ft.Text(info_text, size=18, color=MUTED), opacity=0)

    page.add(ft.Container(
        content=ft.Column([hello, name_box, info_box],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
        alignment=ft.alignment.center,
        height=420,
    ))
    page.update()

    play(page, [
        (0.3, reveal(name_box)),
        (0.5, reveal(hello, opacity=1.0)),
        (0.5, reveal(info_box, opacity=1.0)),
        (1.4, on_done),
    ])