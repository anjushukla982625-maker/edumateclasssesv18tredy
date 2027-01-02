# screens/login.py - animated login: logo slides up, buttons slide in from the side.
import flet as ft
from services.messages import friendly
from config import YOUTUBE_CHANNEL_URL
from services import auth, settings
from screens.theme import (current_bg, TEXT, MUTED, RED, card, field, primary_button, link_button,
                           block_button,
                           anim_box, reveal, play)

ROLE_BUTTONS = [
    ("Teacher", "teacher", ft.Icons.SCHOOL,
     "Upload PDFs and videos, create tests, post notices, mark attendance, and view student results."),
    ("Student", "student", ft.Icons.PERSON,
     "Read notices, open study PDFs and videos, take tests, and check your attendance."),
    ("Driver", "driver", ft.Icons.MONITOR_HEART,
     "Check that the database and file storage are connected, post driver notices, and view teachers and the timetable."),
]


def _role_button(label, icon, description, on_click):
    """A full-width button: icon, label, a chevron, and a short line saying what the role does."""
    return ft.Container(
        content=ft.Column(
            [ft.Row(
                [ft.Icon(icon, color=ft.Colors.ON_PRIMARY_CONTAINER, size=22),
                 ft.Text(label, weight=ft.FontWeight.W_600, size=16,
                         color=ft.Colors.ON_PRIMARY_CONTAINER, expand=True),
                 ft.Icon(ft.Icons.CHEVRON_RIGHT, color=ft.Colors.ON_PRIMARY_CONTAINER)],
                alignment=ft.MainAxisAlignment.START, spacing=14),
             ft.Text(description, size=12, color=ft.Colors.ON_PRIMARY_CONTAINER)],
            spacing=6, tight=True),
        padding=ft.padding.symmetric(horizontal=20, vertical=16),
        border_radius=12,
        bgcolor=ft.Colors.PRIMARY_CONTAINER,
        border=ft.border.all(1, ft.Colors.OUTLINE_VARIANT),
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
            ft.Text(info["app_name"], size=28, weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text("Sign in to continue", size=14, color=MUTED),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=6,
    )
    logo_box = anim_box(logo, dy=0.9)   # starts low, slides up

    buttons = [
        _role_button(label, icon, desc,
                     lambda e, lbl=label, role=role: open_form(page, lbl, role, on_success))
        for label, role, icon, desc in ROLE_BUTTONS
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
        [ft.TextButton("Subscribe to dev's channel", icon=ft.Icons.PLAY_CIRCLE_OUTLINE,
                       on_click=lambda e: page.launch_url(YOUTUBE_CHANNEL_URL),
                       style=ft.ButtonStyle(color=MUTED))],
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
    email.on_submit = lambda e: password.focus()
    msg = ft.Text(color=RED)

    def do_login(e):
        try:
            session = auth.login(email.value.strip(), password.value)
        except Exception as ex:
            msg.value = friendly(ex)
            page.update()
            return
        if session.get("role") != expected_role:
            msg.value = f"This account is not a {label.title()} account."
            page.update()
            return
        on_success(session)

    password.on_submit = lambda e: do_login(e)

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
        block_button("Login", do_login),
        link_button("Forgot password?", forgot),
        link_button("New student? Create an account", lambda e: signup_view(page, on_success))
            if expected_role == "student" else ft.Container(),
        link_button("Back", lambda e: login_view(page, on_success)),
        msg,
    )
    page.add(ft.Container(content=form, padding=ft.padding.all(16)))
    page.update()


def signup_view(page, on_success):
    page.clean()
    page.bgcolor = current_bg()

    name = field("Full name")
    class_f = field("Class (e.g. Class 10)")
    email = field("Email (an address you can read)", keyboard_type=ft.KeyboardType.EMAIL)
    password = field("Password (at least 8 characters)", password=True, can_reveal_password=True)
    confirm = field("Type the password again", password=True, can_reveal_password=True)
    msg = ft.Text(color=RED)
    state = {"email": "", "password": "", "name": "", "class_name": ""}

    def show(text, ok=False):
        msg.color = MUTED if ok else RED
        msg.value = text
        page.update()

    code_row = ft.Column(
        [primary_button("I have verified my email", lambda e: verify(e)),
         link_button("Send the link again", lambda e: resend(e))],
        spacing=10, visible=False,
    )

    def create(e):
        if not name.value.strip():
            return show("Enter your name.")
        if "@" not in email.value or "." not in email.value:
            return show("Enter a valid email address.")
        if len(password.value) < 8:
            return show("The password must be at least 8 characters.")
        if password.value != confirm.value:
            return show("The two passwords do not match.")
        if not (class_f.value or "").strip():
            return show("Type your class, e.g. Class 10.")
        try:
            auth.sign_up(email.value.strip(), password.value, name.value.strip(),
                         "tuition", (class_f.value or "").strip())
        except Exception as ex:
            return show(str(ex) if isinstance(ex, ValueError) else friendly(ex))
        state["email"] = email.value.strip()
        state["password"] = password.value
        state["name"] = name.value.strip()
        state["class_name"] = (class_f.value or "").strip()
        code_row.visible = True
        show("We sent a link to your email. Open it, then tap \"I have verified my email\".", ok=True)

    def verify(e):
        try:
            session = auth.login(state["email"], state["password"])
        except Exception as ex:
            return show(str(ex) if isinstance(ex, ValueError) else friendly(ex))
        if not (session.get("name") or "").strip() and state["name"]:
            session["name"] = state["name"]
        if not (session.get("class_name") or "").strip() and state["class_name"]:
            session["class_name"] = state["class_name"]
        on_success(session)

    def resend(e):
        try:
            auth.resend_sign_up(state["email"], state["password"])
            show("A new link was sent to your email.", ok=True)
        except Exception as ex:
            show(str(ex) if isinstance(ex, ValueError) else friendly(ex))

    form = card(
        ft.Text("Create a student account", size=22, weight=ft.FontWeight.BOLD, color=TEXT),
        name, class_f, email, password, confirm,
        block_button("Create account", create),
        code_row,
        msg,
        link_button("Back to login", lambda e: login_view(page, on_success)),
    )
    page.add(ft.Container(content=form, padding=ft.padding.all(16)))
    page.update()