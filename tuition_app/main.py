# main.py - entry point: update check, login, welcome animation, then the screen for the user's role.
import threading
import traceback
import flet as ft
from services import auth, db, storage
from screens.theme import apply_theme
from screens import test_sets
from services.version import check_for_update
from services.network import is_online
from screens.offline import offline_view
from screens.login import login_view
from screens.intro import welcome_view
from screens.student import student_view
from screens.teacher import teacher_view


CHECK_EVERY = 20   # seconds between "is this account still valid?" checks


def main(page: ft.Page):
    apply_theme(page)
    db.store = page.client_storage
    auth.on_rotate = None                      # sessions are never saved to the phone
    page.client_storage.remove("refresh_token")  # remove any login saved by an older version
    page.title = "D2 Learning Hub"

    page.padding = 16
    page.scroll = ft.ScrollMode.AUTO
    page.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

    login_lock = threading.Lock()   # one login at a time, so screens aren't drawn twice

    watch = {"stop": threading.Event()}   # set when the current login ends
    logout_lock = threading.Lock()

    def close_popups():
        for control in list(page.overlay):
            if getattr(control, "open", False):
                page.close(control)
        page.overlay.clear()

    def logout(reason=None):
        with logout_lock:
            if watch["stop"].is_set():      # already logged out
                return
            watch["stop"].set()
            test_sets.ACTIVE.clear()        # stops any running test timer
            page.on_app_lifecycle_state_change = None
            close_popups()
            storage.set_token(None)         # nothing from the last account is kept
            auth.sign_out()
            page.client_storage.remove("refresh_token")
            db.clear_cache()
            if login_lock.locked():
                login_lock.release()
            show_login()
            if reason:
                page.open(ft.SnackBar(ft.Text(reason), duration=6000))

    def watch_session(token, stop):
        while not stop.wait(CHECK_EVERY):
            try:
                reason = auth.check_session(token)
                if reason and not stop.is_set():
                    logout(reason)
                    return
            except Exception:
                traceback.print_exc()       # try again on the next round

    def go_home(session):
        page.clean()
        if session.get("role") in ("teacher", "driver"):
            teacher_view(page, session, logout)
        else:
            student_view(page, session, logout)
        page.update()

    def on_login(session):
        if not login_lock.acquire(blocking=False):
            return
        token = session.get("token")
        if token:
            storage.set_token(token)
        stop = watch["stop"] = threading.Event()
        threading.Thread(target=watch_session, args=(token, stop), daemon=True).start()
        welcome_view(page, session, lambda: None if stop.is_set() else go_home(session))

    def show_login():
        login_view(page, on_login)
        page.update()

    def open_app():
        # Always start at the login screen. The session lives only while the app is running.
        show_login()

    def start():
        if not is_online():
            offline_view(page, start)
            return
        info = check_for_update()
        if not info or not info["available"]:
            open_app()
            return

        forced = info["forced"]
        if not forced:
            open_app()

        def update_now(e):
            page.launch_url(info["download_url"])

        def later(e):
            page.close(dlg)

        actions = [ft.TextButton("Update now", on_click=update_now)]
        if not forced:
            actions.append(ft.TextButton("Later", on_click=later))
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Update required" if forced else "New version available"),
            content=ft.Text(info.get("message")
                            or f"Version {info['latest_version']} is ready. Please update."),
            actions=actions,
        )
        page.open(dlg)
        page.update()

    start()


ft.app(target=main)