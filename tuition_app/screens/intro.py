# screens/intro.py - welcome animation after login, with today's classes.
import datetime
import flet as ft
from services import db
from screens.theme import empty_state, current_bg, TEXT, MUTED, ACCENT, FIELD, anim_box, reveal, play


def _todays_classes(session):
    """Returns today's subjects for this user's role. Never raises."""
    today = datetime.date.today().strftime("%A")   # e.g. "Monday"
    token = session["token"]
    try:
        if session["role"] == "student":
            rows = db.select("subjects",
                             f"select=subject,class_name,start_time,teacher_name&day=eq.{today}&order=start_time",
                             token)
            cls = session.get("class_name")
            return [r for r in rows if not cls or r.get("class_name") == cls]
        if session["role"] == "teacher":
            return db.select("subjects",
                             f"select=subject,class_name,start_time,teacher_name&day=eq.{today}"
                             f"&teacher_id=eq.{session['uid']}&order=start_time", token)
        return db.select("subjects",
                         f"select=subject,class_name,start_time,teacher_name&day=eq.{today}&order=start_time",
                         token)
    except Exception:
        return []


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

    # The user's photo slides up first, then the welcome text.
    from screens.theme import avatar_widget
    from screens.student import _avatar_url
    avatar_box = anim_box(avatar_widget(_avatar_url(session), 96), dy=0.5, opacity=0)
    hello = anim_box(ft.Text("Welcome back", size=16, color=ACCENT), opacity=0)
    name_box = anim_box(
        ft.Text(session["name"], size=34, weight=ft.FontWeight.BOLD, color=TEXT,
                text_align=ft.TextAlign.CENTER),
        dy=0.9,
    )
    info_box = anim_box(ft.Text(info_text, size=18, color=MUTED), opacity=0)

    classes = _todays_classes(session)
    class_items = []
    for c in classes:
        class_items.append(ft.Container(
            padding=10,
            border_radius=10,
            bgcolor=FIELD,
            content=ft.Row([
                ft.Icon(ft.Icons.MENU_BOOK, color=ACCENT),
                ft.Column([
                    ft.Text(c["subject"], weight=ft.FontWeight.BOLD, color=TEXT),
                    ft.Text(f"{c.get('start_time') or ''}  ·  {c.get('class_name') or ''}  ·  "
                            f"{c.get('teacher_name') or ''}", size=12, color=MUTED),
                ], spacing=2, expand=True),
            ]),
        ))
    if not class_items:
        class_items.append(empty_state("No classes scheduled today.", ft.Icons.EVENT_AVAILABLE))
    today_box = anim_box(
        ft.Column([ft.Text("Today's classes", size=16, weight=ft.FontWeight.BOLD, color=ACCENT),
                   *class_items], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        dy=0.6, opacity=0,
    )

    page.add(ft.Container(
        content=ft.Column([avatar_box, hello, name_box, info_box, today_box],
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
        (0.6, reveal(today_box, opacity=1.0)),
        (1.8, on_done),
    ])