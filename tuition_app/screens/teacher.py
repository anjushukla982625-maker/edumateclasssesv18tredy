# screens/teacher.py - teacher and driver home.
# Teacher: Notices, PDFs, Tests, Students, Teachers, Fees, Attendance, Timetable, Videos, Account.
# Driver: Notices, Teachers, Timetable, System, Account.
import traceback
import flet as ft
from services import auth, db, storage
from screens.theme import (BG, TEXT, MUTED, RED, ACCENT, FIELD, header, card, section_title,
                           field, primary_button, link_button, section_nav, card_grid,
                           flush_reveals, avatar_widget)
from screens.notices import notices_view
from screens import batch2

TEACHER_SECTIONS = [
    ("Notices", ft.Icons.CAMPAIGN),
    ("PDFs", ft.Icons.PICTURE_AS_PDF),
    ("Tests", ft.Icons.QUIZ),
    ("Students", ft.Icons.PEOPLE),
    ("Teachers", ft.Icons.GROUP),
    ("Fees", ft.Icons.PAYMENT),
    ("Attendance", ft.Icons.EVENT_AVAILABLE),
    ("Timetable", ft.Icons.SCHEDULE),
    ("Videos", ft.Icons.VIDEO_LIBRARY),
    ("Account", ft.Icons.PERSON),
]
DRIVER_SECTIONS = [
    ("Notices", ft.Icons.CAMPAIGN),
    ("Teachers", ft.Icons.GROUP),
    ("Timetable", ft.Icons.SCHEDULE),
    ("System", ft.Icons.SETTINGS),
    ("Account", ft.Icons.PERSON),
]

BROWSER_NO_PATH = ("The browser preview can't send files. "
                   "Test uploads on the phone app.")


def _names(token):
    profiles = db.select("profiles", "select=id,full_name,role", token)
    names = {p["id"]: (p.get("full_name") or "Unnamed") for p in profiles}
    roles = {p["id"]: p["role"] for p in profiles}
    return names, roles


def _when(ts):
    return (ts or "")[:16].replace("T", " ")


def _row(icon, icon_color, title, *lines, trailing=None):
    return ft.Container(
        padding=10,
        border_radius=10,
        bgcolor=FIELD,
        content=ft.Row([
            ft.Icon(icon, color=icon_color),
            ft.Column(
                [ft.Text(title, weight=ft.FontWeight.BOLD, color=TEXT)]
                + [ft.Text(line, size=12, color=MUTED) for line in lines],
                spacing=2,
                expand=True,
            ),
            trailing if trailing else ft.Container(),
        ]),
    )


def _avatar_url(session):
    if not session.get("avatar_key"):
        return None
    try:
        return storage.get_download_link(session["avatar_key"])
    except Exception:
        traceback.print_exc()
        return None


def teacher_view(page, session, on_logout):
    page.clean()
    page.bgcolor = BG
    token = session["token"]
    is_driver = session["role"] == "driver"
    msg = ft.Text(color=RED)
    body = card_grid()
    nav_holder = ft.Container()
    header_holder = ft.Container()

    # ---------- Shared controls (created once so typed text stays) ----------
    title_f = field("Title, e.g. Maths Chapter 1", width=360)
    subject_f = field("Subject folder, e.g. maths", width=360)
    file_label = ft.Text("No file chosen", color=MUTED)
    upload_msg = ft.Text(color=RED)
    chosen = {"path": None, "name": None}
    pdf_query = field("Search by title or subject", width=360)
    uploads_count = ft.Text(color=MUTED)
    uploads_list = ft.Column(spacing=8)
    storage_status = {}
    known_keys = []

    tests_count = ft.Text(color=MUTED)
    tests_list = ft.Column(spacing=8)
    q_type = ft.Dropdown(
        label="Question type", width=360, border_radius=12, bgcolor=FIELD, color=TEXT,
        value="mcq",
        options=[ft.dropdown.Option(key="mcq", text="Multiple choice"),
                 ft.dropdown.Option(key="short", text="One word / sentence")],
    )
    q_f = field("Question", width=360)
    a_f = field("Option A", width=360)
    b_f = field("Option B", width=360)
    c_f = field("Option C", width=360)
    d_f = field("Option D", width=360)
    correct_dd = ft.Dropdown(
        label="Correct option", width=360, border_radius=12, bgcolor=FIELD, color=TEXT,
        options=[ft.dropdown.Option(x) for x in ("a", "b", "c", "d")],
    )
    short_ans_f = field("Correct answer (use / for other accepted answers)", width=360)
    q_msg = ft.Text(color=RED)

    students_count = ft.Text(color=MUTED)
    students_list = ft.Column(spacing=8)

    reset_email = field("Email to reset", width=360)

    name_f = field("Your name", width=360, value=session["name"])
    avatar_chosen = {"path": None, "ext": None}
    avatar_status = ft.Text(
        color=MUTED if session.get("avatar_key") else RED,
        value="Picture: set" if session.get("avatar_key")
        else "Picture: not set. Tap Choose picture, then Save profile.",
    )
    avatar_holder = ft.Container()
    email_f = field("Your email", width=360, keyboard_type=ft.KeyboardType.EMAIL)
    current_f = field("Current password", password=True, can_reveal_password=True, width=360)
    new_f = field("New password", password=True, can_reveal_password=True, width=360)

    system_out = ft.Column(spacing=8)

    pdf_query.on_change = lambda e: refresh_pdfs()

    def refresh_header():
        header_holder.content = header(session["name"], "Driver" if is_driver else "Teacher",
                                       lambda e: on_logout(), _avatar_url(session))

    # ---------- File pickers (with clear messages) ----------
    def on_pdf_pick(ev):
        if not ev.files:
            chosen["path"] = None
            chosen["name"] = None
            file_label.value = "No file chosen"
            file_label.color = RED
            upload_msg.color = RED
            upload_msg.value = "No file was selected. Tap Choose PDF and pick a file."
            page.update()
            return
        f = ev.files[0]
        if not f.path:
            chosen["path"] = None
            chosen["name"] = None
            file_label.value = f.name
            file_label.color = RED
            upload_msg.color = RED
            upload_msg.value = BROWSER_NO_PATH
            page.update()
            return
        chosen["path"] = f.path
        chosen["name"] = f.name
        file_label.value = f.name
        file_label.color = TEXT
        upload_msg.color = MUTED
        upload_msg.value = ""
        page.update()

    def on_avatar_pick(ev):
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

    pdf_picker = ft.FilePicker(on_result=on_pdf_pick)
    avatar_picker = ft.FilePicker(on_result=on_avatar_pick)
    page.overlay.clear()
    page.overlay.extend([pdf_picker, avatar_picker])

    # ---------- PDFs ----------
    def refresh_pdfs(e=None):
        try:
            names, roles = _names(token)
            pdfs = db.select("pdfs", "select=id,title,b2_key&order=created_at.desc", token)
            downloads = db.select("downloads", "select=pdf_id,user_id&order=downloaded_at.desc", token)
        except Exception as ex:
            traceback.print_exc()
            uploads_count.value = ""
            uploads_list.controls = [ft.Text(f"Could not load: {str(ex)[:150]}", color=RED)]
            return

        query = (pdf_query.value or "").strip().lower()
        if query:
            pdfs = [p for p in pdfs if query in p["title"].lower() or query in p["b2_key"].lower()]
        known_keys[:] = [p["b2_key"] for p in pdfs]
        uploads_count.value = f"{len(pdfs)} PDF(s) shown"
        items = []
        if not pdfs:
            items.append(ft.Text("No PDFs found.", color=MUTED))
        for p in pdfs:
            dl = [d for d in downloads if d["pdf_id"] == p["id"]]
            people = sorted({names.get(d["user_id"], "Unknown") for d in dl})
            download_line = (f"{len(dl)} download(s) by {len(people)} student(s): " + ", ".join(people)
                             if dl else "No downloads yet")
            status = storage_status.get(p["b2_key"], "not checked")
            items.append(_row(
                ft.Icons.PICTURE_AS_PDF, ACCENT, p["title"], p["b2_key"],
                f"Storage: {status}", download_line,
                trailing=ft.IconButton(icon=ft.Icons.DELETE, icon_color=RED, tooltip="Delete PDF",
                                       on_click=lambda e, pid=p["id"], k=p["b2_key"]: delete_pdf(pid, k)),
            ))
        uploads_list.controls = items

    def delete_pdf(pid, key):
        try:
            storage.delete_file(key)
            db.delete("pdfs", f"id=eq.{pid}", token)
            upload_msg.color = ACCENT
            upload_msg.value = f"Deleted {key}"
        except Exception as ex:
            traceback.print_exc()
            upload_msg.color = RED
            upload_msg.value = f"Delete failed: {str(ex)[:150]}"
        refresh_pdfs()
        page.update()

    def check_storage(e=None):
        if not known_keys:
            refresh_pdfs()
        for key in known_keys:
            storage_status[key] = "in storage" if storage.file_exists(key) else "MISSING"
        refresh_pdfs()
        page.update()

    def upload(e):
        if not chosen["path"]:
            upload_msg.color = RED
            upload_msg.value = "No file to upload. Tap Choose PDF and pick a PDF first."
            page.update()
            return
        if not (title_f.value or "").strip():
            upload_msg.color = RED
            upload_msg.value = "Enter a title for this PDF."
            page.update()
            return
        if not chosen["name"].lower().endswith(".pdf"):
            upload_msg.color = RED
            upload_msg.value = "Only PDF files can be uploaded here."
            page.update()
            return
        folder = (subject_f.value or "general").strip().lower()
        key = f"{folder}/{chosen['name']}"
        upload_msg.color = MUTED
        upload_msg.value = "Uploading... please wait."
        page.update()
        try:
            storage.upload_pdf(chosen["path"], key)
        except Exception as ex:
            traceback.print_exc()
            upload_msg.color = RED
            upload_msg.value = f"Storage upload failed: {str(ex)[:200]}"
            page.update()
            return
        try:
            db.insert("pdfs", {"title": title_f.value.strip(), "b2_key": key,
                               "uploaded_by": session["uid"]}, token)
            upload_msg.color = ACCENT
            upload_msg.value = f"Uploaded: {key}"
            storage_status[key] = "in storage"
            title_f.value = ""
            chosen["path"] = None
            chosen["name"] = None
            file_label.value = "No file chosen"
            file_label.color = MUTED
        except Exception as ex:
            traceback.print_exc()
            upload_msg.color = RED
            upload_msg.value = f"File is in storage, but saving the record failed: {str(ex)[:200]}"
        refresh_pdfs()
        page.update()

    def pdfs_view():
        refresh_pdfs()
        return [
            card(section_title("Upload PDF"), title_f, subject_f, file_label,
                 primary_button("Choose PDF", lambda e: pdf_picker.pick_files(
                     allow_multiple=False, allowed_extensions=["pdf"]), icon=ft.Icons.FOLDER_OPEN),
                 upload_msg,
                 primary_button("Upload", upload, icon=ft.Icons.UPLOAD_FILE)),
            card(section_title("PDF library"), pdf_query, uploads_count, uploads_list,
                 primary_button("Check storage", check_storage, icon=ft.Icons.CLOUD_DONE),
                 primary_button("Refresh", refresh_pdfs, icon=ft.Icons.REFRESH)),
        ]

    # ---------- Tests ----------
    def refresh_tests(e=None):
        try:
            names, roles = _names(token)
            scores = db.select("scores", "select=user_id,score,total,taken_at&order=taken_at.desc", token)
        except Exception as ex:
            traceback.print_exc()
            tests_count.value = ""
            tests_list.controls = [ft.Text(f"Could not load: {str(ex)[:150]}", color=RED)]
            return
        tests_count.value = f"{len(scores)} test result(s)"
        items = []
        if not scores:
            items.append(ft.Text("No one has taken a test yet.", color=MUTED))
        for s in scores:
            items.append(_row(ft.Icons.ASSIGNMENT_TURNED_IN, ACCENT,
                              names.get(s["user_id"], "Unknown"),
                              f"Score: {s['score']} / {s['total']}", _when(s.get("taken_at"))))
        tests_list.controls = items

    def add_question(e):
        if not q_f.value:
            q_msg.color = RED
            q_msg.value = "Enter the question."
            page.update()
            return
        try:
            if q_type.value == "short":
                if not short_ans_f.value:
                    q_msg.color = RED
                    q_msg.value = "Enter the correct answer."
                    page.update()
                    return
                db.insert("questions", {"question": q_f.value, "question_type": "short",
                                        "answer_text": short_ans_f.value.strip(),
                                        "answer": None}, token)
            else:
                if not correct_dd.value:
                    q_msg.color = RED
                    q_msg.value = "Pick the correct option."
                    page.update()
                    return
                db.insert("questions", {"question": q_f.value, "question_type": "mcq",
                                        "option_a": a_f.value, "option_b": b_f.value,
                                        "option_c": c_f.value, "option_d": d_f.value,
                                        "answer": correct_dd.value}, token)
            q_msg.color = ACCENT
            q_msg.value = "Question added."
            q_f.value = a_f.value = b_f.value = c_f.value = d_f.value = ""
            short_ans_f.value = ""
            correct_dd.value = None
        except Exception as ex:
            traceback.print_exc()
            q_msg.color = RED
            q_msg.value = f"Failed: {str(ex)[:200]}"
        page.update()

    def tests_view():
        refresh_tests()
        return [
            card(section_title("Add a question"), q_type, q_f,
                 a_f, b_f, c_f, d_f, correct_dd,
                 short_ans_f, q_msg,
                 primary_button("Add question", add_question, icon=ft.Icons.ADD)),
            card(section_title("Test results"), tests_count, tests_list,
                 primary_button("Refresh", refresh_tests, icon=ft.Icons.REFRESH)),
        ]

    # ---------- Students ----------
    def refresh_students(e=None):
        try:
            names, roles = _names(token)
            downloads = db.select("downloads", "select=pdf_id,user_id", token)
            scores = db.select("scores", "select=user_id,score,total,taken_at&order=taken_at.desc", token)
            logins = {p["id"]: p.get("last_login")
                      for p in db.select("profiles", "select=id,last_login", token)}
        except Exception as ex:
            traceback.print_exc()
            students_count.value = ""
            students_list.controls = [ft.Text(f"Could not load: {str(ex)[:150]}", color=RED)]
            return

        students = sorted([uid for uid, role in roles.items() if role == "student"],
                          key=lambda uid: names.get(uid, "").lower())
        students_count.value = f"{len(students)} student(s)"
        items = []
        if not students:
            items.append(ft.Text("No students yet.", color=MUTED))
        for uid in students:
            pdf_count = len({d["pdf_id"] for d in downloads if d["user_id"] == uid})
            mine = [s for s in scores if s["user_id"] == uid]
            last = (f"Last test: {mine[0]['score']} / {mine[0]['total']}" if mine else "No test yet")
            items.append(_row(ft.Icons.PERSON, ACCENT, names.get(uid, "Unnamed"),
                              f"{pdf_count} PDF(s) downloaded",
                              f"{len(mine)} test(s) done. {last}",
                              f"Last login: {_when(logins.get(uid)) or 'never'}"))
        students_list.controls = items

    def students_view():
        refresh_students()
        return [card(section_title("Students"), students_count, students_list,
                     primary_button("Refresh", refresh_students, icon=ft.Icons.REFRESH))]

    # ---------- System check (driver) ----------
    def run_check(name, fn):
        try:
            ok, detail = fn()
        except Exception as ex:
            traceback.print_exc()
            ok, detail = False, str(ex)[:150]
        system_out.controls.append(_row(
            ft.Icons.CHECK_CIRCLE if ok else ft.Icons.ERROR, ACCENT if ok else RED, name, detail))
        page.update()

    def check_database():
        db.select("profiles", "select=id&limit=1", token)
        return True, "Connected to the database"

    def system_view():
        system_out.controls = []
        return [card(
            section_title("System check"),
            ft.Text("Tap a check to see if the database and file storage are connected.",
                    color=MUTED, size=12),
            primary_button("Check database", lambda e: run_check("Database", check_database),
                           icon=ft.Icons.STORAGE),
            primary_button("Check storage", lambda e: run_check("Storage", storage.check_connection),
                           icon=ft.Icons.CLOUD_DONE),
            system_out,
        )]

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
                storage.upload_file(avatar_chosen["path"], key)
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

    def send_reset(e):
        if reset_email.value:
            auth.send_password_reset(reset_email.value.strip())
            msg.color = ACCENT
            msg.value = "Reset link sent."
        else:
            msg.color = RED
            msg.value = "Enter an email."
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
        cards = [
            card(section_title("Edit profile"),
                 avatar_holder,
                 name_f, avatar_status,
                 primary_button("Choose picture", lambda e: avatar_picker.pick_files(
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
        if not is_driver:
            cards.append(card(section_title("Reset a student's or staff password"),
                              reset_email,
                              ft.Text("Works only for real email addresses.", color=MUTED, size=12),
                              primary_button("Send reset link", send_reset, icon=ft.Icons.MAIL)))
        return cards

    # ---------- Section switching ----------
    builders = {
        "Notices": lambda: notices_view(page, token, session["uid"], True, show, None),
        "PDFs": pdfs_view,
        "Tests": tests_view,
        "Students": students_view,
        "Teachers": lambda: batch2.teachers_student(page, token),
        "Fees": lambda: batch2.fees_staff(page, token, show),
        "Attendance": lambda: batch2.attendance_staff(page, token, show),
        "Timetable": lambda: batch2.timetable(page, token, True, show, session["uid"], session["name"]),
        "Videos": lambda: batch2.videos(page, token, True, show),
        "System": system_view,
        "Account": account_view,
    }
    options = DRIVER_SECTIONS if is_driver else TEACHER_SECTIONS

    def show(name):
        msg.value = ""
        body.controls = [ft.ProgressRing(color=ACCENT)]
        nav_holder.content = section_nav(options, show, selected=name)
        page.update()
        try:
            controls = builders[name]() or []
        except Exception as ex:
            traceback.print_exc()
            controls = [ft.Text(f"Could not open {name}: {str(ex)[:200]}", color=RED)]
        body.controls = list(controls) + [msg]
        page.update()
        flush_reveals(page)

    refresh_header()
    page.add(header_holder, nav_holder, body)
    show("Notices")