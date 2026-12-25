# screens/intro.py - welcome animation after login: name slides up, class fades in, then home opens.
import flet as ft
from screens.theme import BG, TEXT, MUTED, ACCENT, anim_box, reveal, play


def welcome_view(page, session, on_done):
    page.clean()
    page.bgcolor = BG

    class_name = session.get("class_name") or "Not set yet"
    hello = anim_box(ft.Text("Welcome back", size=16, color=ACCENT), opacity=0)
    name_box = anim_box(
        ft.Text(session["name"], size=34, weight=ft.FontWeight.BOLD, color=TEXT,
                text_align=ft.TextAlign.CENTER),
        dy=0.9,
    )
    class_box = anim_box(ft.Text(f"Class: {class_name}", size=18, color=MUTED), opacity=0)

    page.add(ft.Container(
        content=ft.Column([hello, name_box, class_box],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
        alignment=ft.alignment.center,
        height=420,
    ))
    page.update()

    play(page, [
        (0.3, reveal(name_box)),
        (0.5, reveal(hello, opacity=1.0)),
        (0.5, reveal(class_box, opacity=1.0)),
        (1.4, on_done),
    ])
