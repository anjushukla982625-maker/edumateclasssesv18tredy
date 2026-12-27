# screens/student.py - student home: Notices, PDFs, Tests, Timetable, Teachers, Fees,
# Attendance, Videos, Account.
import threading
import time
import traceback
import uuid
from services import api
import flet as ft
from screens import test_sets
from services import auth, db, storage
from screens.theme import (retry_card, empty_state, current_bg, BG, TEXT, MUTED, RED, ACCENT, header, card, section_title,
                           field, primary_button, link_button, section_nav, card_grid,
                           flush_reveals, avatar_widget)
from screens.notices import notices_view
from screens import batch2

TEST_SECONDS = 300   # test time limit in seconds (5 minutes)

STUDENT_SECTIONS = [
    ("Notices", ft.Icons.CAMPAIGN),
    ("PDFs", ft.Icons.PICTURE_AS_PDF),
    ("Tests", ft.Icons.QUIZ),
    ("Timetable", ft.Icons.SCHEDULE),
    ("Teachers", ft.Icons.GROUP),
    ("Fees", ft.Icons.PAYMENT),
    ("Attendance", ft.Icons.EVENT_AVAILABLE),
    ("Videos", ft.Icons.VIDEO_LIBRARY),
    ("Account", ft.Icons.PERSON),
]

BROWSER_NO_PATH = ("The browser preview can't send files. "
                   "Test uploads on the phone app.")


def _avatar_url(session):
    if not session.get("avatar_key"):
        return None
    try:
        return storage.get_download_link(session["avatar_key"])
    except Exception:
        traceback.print_exc()
        return None


def _when(ts):
    return (ts or "")[:16].replace("T", " ")


def _is_correct(q, mine):
    if q.get("question_type") == "short":
        accepted = [a.strip().lower() for a in (q.get("answer_text") or "").split("/") if a.strip()]
        return bool(mine) and mine.strip().lower() in accepted
    return mine == q.get("answer")


def student_view(page, session, on_logout):
    page.clean()
    page.bgcolor = current_bg()
    token = session["token"]
    msg = ft.Text(color=RED)
    body = card_grid()
    nav_holder = ft.Container()
    header_holder = ft.Container()

    # ---------- Account fields ----------
    name_f = field("Your name", value=session["name"])
    avatar_chosen = {"path": None, "ext": None}
    avatar_status = ft.Text(
        color=MUTED if session.get("avatar_key") else RED,
        value="Picture: set" if session.get("avatar_key")
        else "Picture: not set. Tap Choose picture, then Save profile.",
    )
    avatar_holder = ft.Container()
    email_f = field("Your email", keyboard_type=ft.KeyboardType.EMAIL)
    current_f = field("Current password", password=True, can_reveal_password=True)
    new_f = field("New password", password=True, can_reveal_password=True)

    def refresh_header():
        header_holder.content = header(f"Welcome, {session['name']}", "Student",
                                       lambda e: (current_test.update(id=None), test_sets.ACTIVE.pop(token, None), on_logout()), _avatar_url(session))

    def on_pick(ev):
        if not ev.files:
            avatar_chosen["path"] = None
            avatar_status.color = RED
            avatar_status.value = "No picture was selected. Tap Choose picture and pick an image."
            page.update()
            return
        f = ev.files[0]
        if not f.path:
            avatar_chosen["path"] = None
            avatar_status.color = RED
            avatar_status.value = BROWSER_NO_PATH
            page.update()
            return
        avatar_chosen["path"] = f.path
        avatar_chosen["ext"] = f.name.rsplit(".", 1)[-1].lower()
        avatar_status.color = MUTED
        avatar_status.value = f"New picture: {f.name} (tap Save profile)"
        page.update()

    picker = ft.FilePicker(on_result=on_pick)
    page.overlay.clear()
    page.overlay.append(picker)

    # ---------- PDFs (search) ----------
    pdf_search = field("Search by title or subject")
    pdf_list = ft.Column(spacing=8)
    pdf_cache = []

    def open_pdf(pdf_id, key):
        # The server counts the download only when it issues the link.
        try:
            url = storage.get_download_link(key)
        except Exception as ex:
            traceback.print_exc()
            msg.color = RED
            msg.value = f"Could not open the file: {str(ex)[:150]}"
            page.update()
            return
        page.launch_url(url)

    def draw_pdfs():
        query = (pdf_search.value or "").strip().lower()
        shown = [p for p in pdf_cache
                 if not query or query in p["title"].lower() or query in p["b2_key"].lower()]
        pdf_list.controls = []
        if not pdf_cache:
            pdf_list.controls.append(empty_state("No files yet.", ft.Icons.PICTURE_AS_PDF))
        elif not shown:
            pdf_list.controls.append(empty_state("No match for your search.", ft.Icons.SEARCH_OFF))
        for p in shown:
            pdf_list.controls.append(primary_button(
                p["title"], lambda e, i=p["id"], k=p["b2_key"]: open_pdf(i, k),
                icon=ft.Icons.PICTURE_AS_PDF, color="#e05a00"))

    def load_pdfs():
        try:
            pdf_cache[:] = db.select("pdfs", "select=id,title,b2_key&order=created_at.desc", token)
        except Exception as ex:
            msg.color = RED
            msg.value = f"Could not load files: {str(ex)[:150]}"
            pdf_cache[:] = []
        draw_pdfs()

    pdf_search.on_change = lambda e: draw_pdfs()

    def pdfs_view():
        load_pdfs()
        return [card(section_title("Study PDFs"), pdf_search, pdf_list,
                     primary_button("Refresh", lambda e: show("PDFs"), icon=ft.Icons.REFRESH))]

    # ---------- Tests ----------
    test_area = ft.Column(spacing=10)
    current_test = {"id": None}   # only the newest test's timer may submit

    def start_test(e):
        test_area.controls.clear()
        try:
            qs = db.select("questions",
                           "select=id,question,question_type,option_a,option_b,option_c,option_d&order=id",
                           token)
            done = db.select("attempt_answers", f"select=question_id&user_id=eq.{session['uid']}", token)
            done_ids = {d["question_id"] for d in done}
            qs = [q for q in qs if q["id"] not in done_ids]
        except Exception as ex:
            msg.color = RED
            msg.value = f"Could not load tests: {str(ex)[:150]}"
            page.update()
            return
        if not qs:
            test_area.controls.append(empty_state("No new questions. You have answered them all.", ft.Icons.QUIZ))
            page.update()
            return

        answers = {}
        state = {"done": False, "busy": False, "attempt_id": str(uuid.uuid4())}
        timer_label = ft.Text("", size=18, weight=ft.FontWeight.BOLD, color=ACCENT)
        retry_btn = primary_button("Retry save", lambda e: submit(), icon=ft.Icons.REFRESH)
        retry_btn.visible = False

        def choose(q_id):
            def handler(ev):
                answers[str(q_id)] = ev.control.value
            return handler

        def typed(q_id):
            def handler(ev):
                answers[str(q_id)] = ev.control.value
            return handler

        current_test["id"] = state["attempt_id"]
        test_area.controls.append(timer_label)
        for number, q in enumerate(qs, start=1):
            test_area.controls.append(
                ft.Text(f"{number}. {q['question']}", weight=ft.FontWeight.BOLD, color=TEXT))
            if q.get("question_type") == "short":
                test_area.controls.append(field("Your answer", on_change=typed(q["id"])))
            else:
                test_area.controls.append(ft.RadioGroup(
                    on_change=choose(q["id"]),
                    content=ft.Column([
                        ft.Radio(value=letter,
                                 label=f"{letter.upper()}) {q['option_' + letter]}",
                                 label_style=ft.TextStyle(color=TEXT))
                        for letter in ("a", "b", "c", "d")
                    ]),
                ))

        def show_result(result):
            test_area.controls.clear()
            test_area.controls.append(ft.Text(
                f"You scored {result['score']} / {result['total']}",
                size=22, weight=ft.FontWeight.BOLD, color=ACCENT))
            test_area.controls.append(ft.Text(
                "Short answers are checked by AI. Your teacher reviews them and can change the score.",
                color=MUTED, size=12))
            test_area.controls.append(section_title("Answer review"))
            for number, item in enumerate(result["review"], start=1):
                test_area.controls.append(card(
                    ft.Text(f"{number}. {item['question']}", weight=ft.FontWeight.BOLD, color=TEXT),
                    ft.Text({True: "Correct", False: "Wrong", None: "Waiting for teacher"}[item["right"]]
                            + f". Your answer: {item['your']}",
                            color={True: ACCENT, False: RED, None: MUTED}[item["right"]]),
                    ft.Text(("Teacher checked" if item.get("checked") else f"AI: {item.get('reason') or 'exact match'}")
                            if item.get("short") else "", color=MUTED, size=12),
                    ft.Text(f"Correct answer: {item['correct']}", color=MUTED),
                ))
            page.update()

        def submit(ev=None):
            # Retry-safe: the same attempt_id is sent again, so the server never saves two scores.
            if state["done"] or state["busy"]:
                return
            state["busy"] = True
            msg.value = ""
            retry_btn.visible = False
            page.update()
            try:
                result = api.submit_test(token, state["attempt_id"], dict(answers),
                                         [q["id"] for q in qs])
            except Exception as ex:
                traceback.print_exc()
                state["busy"] = False
                msg.color = RED
                msg.value = (f"Could not save your score: {str(ex)[:150]}. "
                             "Your answers are kept. Tap Retry save.")
                retry_btn.visible = True
                page.update()
                return
            state["done"] = True
            state["busy"] = False
            show_result(result)

        def tick():
            for remaining in range(TEST_SECONDS, -1, -1):
                if state["done"] or current_test["id"] != state["attempt_id"]:
                    return
                timer_label.value = f"Time left: {remaining // 60:02d}:{remaining % 60:02d}"
                try:
                    page.update()
                except Exception:
                    return
                if remaining == 0:
                    break
                time.sleep(1)
            submit()

        test_area.controls.append(retry_btn)
        test_area.controls.append(primary_button("Submit answers", submit, icon=ft.Icons.CHECK))
        page.update()
        threading.Thread(target=tick, daemon=True).start()

    def tests_view():
        history = ft.Column(spacing=6)
        try:
            rows = db.select("scores",
                             f"select=score,total,taken_at&user_id=eq.{session['uid']}&order=taken_at.desc",
                             token)
            if not rows:
                history.controls.append(empty_state("No tests taken yet.", ft.Icons.QUIZ))
            for r in rows:
                pct = round(100 * r["score"] / r["total"]) if r["total"] else 0
                history.controls.append(ft.Text(
                    f"{_when(r.get('taken_at'))}   {r['score']} / {r['total']}   ({pct}%)", color=TEXT))
        except Exception as ex:
            history.controls.append(ft.Text(f"Could not load history: {str(ex)[:150]}", color=RED))

        return [
            card(section_title("Tests"),
                 ft.Text(f"You have {TEST_SECONDS // 60} minutes per test.", color=MUTED, size=12),
                 primary_button("Start test", start_test, icon=ft.Icons.QUIZ),
                 test_area),
            card(section_title("My test history"), history,
                 primary_button("Refresh", lambda e: show("Tests"), icon=ft.Icons.REFRESH)),
        ]

    # ---------- Account ----------
    def save_profile(e):
        new_name = (name_f.value or "").strip()
        if not new_name:
            msg.color = RED
            msg.value = "Enter your name."
            page.update()
            return

        key = session.get("avatar_key")
        if avatar_chosen["path"]:
            key = f"avatars/{session['uid']}.{avatar_chosen['ext']}"
            try:
                key = storage.upload_avatar(avatar_chosen["path"], f"{session['uid']}.{avatar_chosen['ext']}")
            except Exception as ex:
                traceback.print_exc()
                msg.color = RED
                msg.value = f"Picture upload failed: {str(ex)[:200]}"
                page.update()
                return

        try:
            db.update("profiles", f"id=eq.{session['uid']}",
                      {"full_name": new_name, "avatar_key": key}, token)
        except Exception as ex:
            traceback.print_exc()
            msg.color = RED
            msg.value = f"Could not save profile: {str(ex)[:200]}"
            page.update()
            return

        session["name"] = new_name
        session["avatar_key"] = key
        avatar_chosen["path"] = None
        avatar_holder.content = avatar_widget(_avatar_url(session), 96)
        refresh_header()

        if key:
            avatar_status.color = MUTED
            avatar_status.value = "Picture: set"
            msg.color = ACCENT
            msg.value = "Profile saved."
        else:
            avatar_status.color = RED
            avatar_status.value = "Picture: not set. Tap Choose picture, then Save profile."
            msg.color = ACCENT
            msg.value = "Name saved. No picture was saved because none was chosen."
        page.update()

    def change_pw(e):
        if len(new_f.value or "") < 6:
            msg.color = RED
            msg.value = "New password must be at least 6 characters."
            page.update()
            return
        try:
            auth.change_password_with_email(session, (email_f.value or "").strip(),
                                            current_f.value or "", new_f.value)
            current_f.value = ""
            new_f.value = ""
            msg.color = ACCENT
            msg.value = "Password changed."
        except Exception as ex:
            msg.color = RED
            msg.value = str(ex)
        page.update()

    def forgot(e):
        if not email_f.value:
            msg.color = RED
            msg.value = "Type your email first."
        else:
            auth.send_password_reset(email_f.value.strip())
            msg.color = ACCENT
            msg.value = "If this email exists, a reset link was sent."
        page.update()

    def account_view():
        avatar_holder.content = avatar_widget(_avatar_url(session), 96)
        return [
            card(section_title("Edit profile"),
                 avatar_holder,
                 name_f, avatar_status,
                 primary_button("Choose picture", lambda e: picker.pick_files(
                     allow_multiple=False, allowed_extensions=["png", "jpg", "jpeg"]),
                     icon=ft.Icons.IMAGE),
                 primary_button("Save profile", save_profile, icon=ft.Icons.SAVE)),
            card(section_title("Change password"),
                 ft.Text("Enter your email and current password to confirm it is you.",
                         color=MUTED, size=12),
                 email_f, current_f, new_f,
                 primary_button("Change password", change_pw, icon=ft.Icons.LOCK),
                 link_button("Forgot password? Email me a reset link", forgot)),
        ]

    # ---------- Section switching ----------
    builders = {
        "Notices": lambda: notices_view(page, token, session["uid"], False, show,
                                        session.get("class_name")),
        "PDFs": pdfs_view,
        "Tests": lambda: test_sets.student_tests(page, token, session, show),
        "Timetable": lambda: batch2.timetable(page, token, False, show),
        "Teachers": lambda: batch2.teachers_student(page, token),
        "Fees": lambda: batch2.fees_student(page, token, session["uid"]),
        "Attendance": lambda: batch2.attendance_student(page, token, session["uid"]),
        "Videos": lambda: batch2.videos(page, token, False, show),
        "Account": account_view,
    }

    def show(name):
        if token in test_sets.ACTIVE:
            page.open(ft.SnackBar(ft.Text("Submit your test first.")))
            return
        msg.value = ""
        body.controls = [ft.ProgressRing(color=ACCENT)]
        nav_holder.content = section_nav(STUDENT_SECTIONS, show, selected=name)
        db.failed = False
        page.update()
        try:
            controls = builders[name]() or []
        except Exception as ex:
            traceback.print_exc()
            controls = [retry_card(f"Could not open {name}. Check your connection and try again.",
                                   lambda: show(name))]
        else:
            if db.failed:
                controls = [retry_card("Offline: showing saved data where available.",
                                       lambda: show(name))] + list(controls)
        body.controls = list(controls) + [msg]
        page.update()
        flush_reveals(page)

    refresh_header()
    page.add(header_holder, nav_holder, body)
    show("Notices")