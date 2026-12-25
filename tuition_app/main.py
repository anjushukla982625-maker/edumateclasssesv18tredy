# main.py - app entry point: login, welcome animation, then the screen for the user's role.
import flet as ft
from screens.login import login_view
from screens.intro import welcome_view
from screens.student import student_view
from screens.teacher import teacher_view


def main(page: ft.Page):
    page.title = "Tuition App"
    page.padding = 16
    page.scroll = ft.ScrollMode.AUTO

    def logout():
        show_login()

    def go_home(session):
        page.clean()
        if session["role"] in ("teacher", "driver"):
            teacher_view(page, session, logout)
        else:
            student_view(page, session, logout)
        page.update()

    def on_login(session):
        welcome_view(page, session, lambda: go_home(session))

    def show_login():
        login_view(page, on_login)
        page.update()

    show_login()


ft.app(target=main)
