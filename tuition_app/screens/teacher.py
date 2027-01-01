# screens/teacher.py - teacher and driver home.
# Teacher: Notices, PDFs, Tests, Students, Teachers, Fees, Attendance, Timetable, Videos, Account.
# Driver: Notices, Teachers, Timetable, System, Account.
import traceback
from services import api
import flet as ft
from screens.theme import reveal_body
from services.messages import friendly
from screens import test_sets
from services import auth, db, storage
from screens.theme import (confirm, toast, loading, retry_card, empty_state, current_bg, BG, TEXT, MUTED, RED, ACCENT, FIELD, header, card, section_title,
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

BROWSER_NO_PATH = ("Uploads work in the Android app. Open it on your phone to upload. "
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
    page.bgcolor = current_bg()
    token = session["token"]
    is_driver = session["role"] == "driver"
    msg = ft.Text(color=RED)
    body = card_grid()
    nav_holder = ft.Container()
    header_holder = ft.Container()

    # ---------- Shared controls (created once so typed text stays) ----------
    title_f = field("Title, e.g. Maths Chapter 1")
    subject_f = field("Subject folder, e.g. maths")
    file_label = ft.Text("No file chosen", color=MUTED)
    upload_msg = ft.Text(color=RED)
    chosen = {"path": None, "name": None}
    pdf_query = field("Search by title or subject")
    uploads_count = ft.Text(color=MUTED)
    uploads_list = ft.Column(spacing=8)
    storage_status = {}
    known_keys = []

    tests_count = ft.Text(color=MUTED)
    tests_list = ft.Column(spacing=8)
    q_type = ft.Dropdown(
        label="Question type", border_radius=12, bgcolor=FIELD, color=TEXT,
        value="mcq",
        options=[ft.dropdown.Option(key="mcq", text="Multiple choice"),
                 ft.dropdown.Option(key="short", text="One word / sentence")],
    )
    q_f = field("Question")
    a_f = field("Option A")
    b_f = field("Option B")
    c_f = field("Option C")
    d_f = field("Option D")
    correct_dd = ft.Dropdown(
        label="Correct option", border_radius=12, bgcolor=FIELD, color=TEXT,
        options=[ft.dropdown.Option(x) for x in ("a", "b", "c", "d")],
    )
    short_ans_f = field("Correct answer (use / for other accepted answers)")
    q_msg = ft.Text(color=RED)

    correct_dd.width = 220

    def show_fields(e=None):
        short = q_type.value == "short"
        for box in (a_f, b_f, c_f, d_f, correct_dd):
            box.visible = not short
        short_ans_f.visible = short
        if e:
            page.update()

    q_type.on_change = show_fields
    show_fields()

    students_count = ft.Text(color=MUTED)
    students_list = ft.Column(spacing=8)

    reset_email = field("Email to reset")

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
            uploads_list.controls = [ft.Text(f"Could not load: {friendly(ex)}", color=RED)]
            return

        query = (pdf_query.value or "").strip().lower()
        if query:
            pdfs = [p for p in pdfs if query in p["title"].lower() or query in p["b2_key"].lower()]
        known_keys[:] = [p["b2_key"] for p in pdfs]
        uploads_count.value = f"{len(pdfs)} PDF(s) shown"
        items = []
        if not pdfs:
            items.append(empty_state("No PDFs found.", ft.Icons.PICTURE_AS_PDF))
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
                                       on_click=lambda e, pid=p["id"], k=p["b2_key"]: confirm(page, "Delete this PDF?", "Students will no longer see it.", lambda: delete_pdf(pid, k))),
            ))
        uploads_list.controls = items

    def delete_pdf(pid, key):
        try:
            storage.delete_material("pdfs", pid)
            upload_msg.color = ACCENT
            upload_msg.value = f"Deleted {key}"
        except Exception as ex:
            traceback.print_exc()
            upload_msg.color = RED
            upload_msg.value = f"Delete failed: {friendly(ex)}"
        refresh_pdfs()
        page.update()

    def check_storage(e=None):
        if not known_keys:
            refresh_pdfs()
        try:
            exists = storage.files_exist(known_keys)
        except Exception as ex:
            upload_msg.color = RED
            upload_msg.value = f"Storage check failed: {friendly(ex)}"
            page.update()
            return
        for key in known_keys:
            storage_status[key] = "in storage" if exists.get(key) else "MISSING"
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
        upload_msg.color = MUTED
        upload_msg.value = "Uploading... please wait."
        page.update()
        try:
            storage.upload_material(chosen["path"], folder, chosen["name"], kind="pdf",
                                    title=title_f.value.strip(), subject=folder)
            upload_msg.color = ACCENT
            upload_msg.value = f"Uploaded: {folder}/{chosen['name']}"
            toast(page, f"Uploaded {folder}/{chosen['name']}")
            title_f.value = ""
            chosen["path"] = None
            chosen["name"] = None
            file_label.value = "No file chosen"
            file_label.color = MUTED
        except Exception as ex:
            traceback.print_exc()
            upload_msg.color = RED
            upload_msg.value = f"Upload failed: {friendly(ex)}"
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
            tests_list.controls = [ft.Text(f"Could not load: {friendly(ex)}", color=RED)]
            return
        tests_count.value = f"{len(scores)} test result(s)"
        items = []
        if not scores:
            items.append(empty_state("No one has taken a test yet.", ft.Icons.QUIZ))
        for s in scores:
            items.append(_row(ft.Icons.ASSIGNMENT_TURNED_IN, ACCENT,
                              names.get(s["user_id"], "Unknown"),
                              f"Score: {s['score']} / {s['total']}", _when(s.get("taken_at"))))
        tests_list.controls = items

    review_list = ft.Column(spacing=8)

    def mark(answer_id, correct):
        def handler(e):
            try:
                api.review_answer(token, answer_id, correct)
            except Exception as ex:
                review_list.controls.insert(0, ft.Text(f"Not saved: {friendly(ex)}", color=RED))
                page.update()
                return
            refresh_reviews()
            refresh_tests()
            page.update()
        return handler

    def refresh_reviews(e=None):
        try:
            names, _ = _names(token)
            rows = db.select("attempt_answers",
                             "select=*&question_type=eq.short&teacher_ok=is.null&given=neq.&order=id&limit=30",
                             token)
        except Exception as ex:
            review_list.controls = [ft.Text(f"Could not load: {friendly(ex)}", color=RED)]
            return
        verdict = {True: "right", False: "wrong", None: "not checked"}
        review_list.controls = [card(
            ft.Text(f"{names.get(r['user_id'], 'Unknown')}: {r['question']}",
                    weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text(f"Student: {r['given']}", color=TEXT),
            ft.Text(f"Expected: {r['expected']}", color=MUTED),
            ft.Text(f"AI: {verdict[r['ai_ok']]}. {r.get('ai_reason') or ''}", color=ACCENT),
            primary_button("Mark right", mark(r["id"], True), icon=ft.Icons.CHECK),
            primary_button("Mark wrong", mark(r["id"], False), icon=ft.Icons.CLOSE),
        ) for r in rows] or [empty_state("Nothing to check.", ft.Icons.TASK_ALT)]
        if e:
            page.update()

    editing = {"id": None, "delete": None}
    question_list = ft.Column(spacing=8)

    def set_type(kind):
        q_type.value = kind
        if q_type.on_change:
            q_type.on_change(None)

    def edit_q(q):
        def handler(e):
            editing["id"] = q["id"]
            set_type(q["question_type"] or "mcq")
            q_f.value = q["question"]
            a_f.value, b_f.value, c_f.value, d_f.value = (q.get("option_" + x) or "" for x in "abcd")
            correct_dd.value = q.get("answer")
            short_ans_f.value = q.get("answer_text") or ""
            q_msg.color = ACCENT
            q_msg.value = "Editing: change the question above, then tap Add question to save."
            page.update()
        return handler

    def delete_q(q_id):
        def handler(e):
            if editing["delete"] != q_id:      # first tap asks, second tap deletes
                editing["delete"] = q_id
                e.control.text = "Tap again to delete"
                page.update()
                return
            try:
                api.delete_question(token, q_id)
                if editing["id"] == q_id:
                    editing["id"] = None
                refresh_questions()
            except Exception as ex:
                question_list.controls.insert(0, ft.Text(f"Not deleted: {friendly(ex)}", color=RED))
            page.update()
        return handler

    def refresh_questions(e=None):
        editing["delete"] = None
        try:
            qs = api.list_questions(token)
            question_list.controls = [card(
                ft.Text(q["question"], color=TEXT),
                primary_button("Edit", edit_q(q), icon=ft.Icons.EDIT),
                primary_button("Delete", delete_q(q["id"]), icon=ft.Icons.DELETE),
            ) for q in qs] or [empty_state("No questions yet.", ft.Icons.QUIZ)]
        except Exception as ex:
            question_list.controls = [ft.Text(f"Could not load: {friendly(ex)}", color=RED)]
        if e:
            page.update()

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
                api.add_question(token, question=q_f.value.strip(), question_type="short",
                                 answer_text=short_ans_f.value.strip(), question_id=editing["id"])
            else:
                if not correct_dd.value:
                    q_msg.color = RED
                    q_msg.value = "Pick the correct option."
                    page.update()
                    return
                api.add_question(token, question=q_f.value.strip(), question_type="mcq",
                                 option_a=a_f.value, option_b=b_f.value, option_c=c_f.value,
                                 option_d=d_f.value, answer=correct_dd.value,
                                 question_id=editing["id"])
            q_msg.color = ACCENT
            q_msg.value = "Question saved."
            editing["id"] = None
            refresh_questions()
            q_f.value = a_f.value = b_f.value = c_f.value = d_f.value = ""
            short_ans_f.value = ""
            correct_dd.value = None
        except Exception as ex:
            traceback.print_exc()
            q_msg.color = RED
            q_msg.value = f"Failed: {friendly(ex)}"
        page.update()


    # ---------- Students ----------
    def set_access(uid, disabled):
        from screens.theme import confirm, toast
        def do_it():
            try:
                db.update("profiles", f"id=eq.{uid}", {"disabled": disabled}, token)
                toast(page, "Access removed." if disabled else "Access restored.", ok=True)
            except Exception as ex:
                traceback.print_exc()
                toast(page, f"Could not change access: {friendly(ex)}", ok=False)
            refresh_students()
            page.update()
        if disabled:
            confirm(page, "Remove this student's access?",
                    "They will not be able to sign in until you restore it.", do_it,
                    yes_text="Remove")
        else:
            do_it()

    def refresh_students(e=None):
        try:
            names, roles = _names(token)
            downloads = db.select("downloads", "select=pdf_id,user_id", token)
            scores = db.select("scores", "select=user_id,score,total,taken_at&order=taken_at.desc", token)
            profiles_by_id = {p["id"]: p for p in
                              db.select("profiles", "select=id,last_login,institution,class_name,disabled", token)}
            logins = {pid: p.get("last_login") for pid, p in profiles_by_id.items()}
        except Exception as ex:
            traceback.print_exc()
            students_count.value = ""
            students_list.controls = [ft.Text(f"Could not load: {friendly(ex)}", color=RED)]
            return

        students = sorted([uid for uid, role in roles.items() if role == "student"],
                          key=lambda uid: names.get(uid, "").lower())
        students_count.value = f"{len(students)} student(s)"
        items = []
        if not students:
            items.append(empty_state("No students yet.", ft.Icons.PEOPLE))
        for uid in students:
            pdf_count = len({d["pdf_id"] for d in downloads if d["user_id"] == uid})
            prof = profiles_by_id.get(uid, {})
            mine = [s for s in scores if s["user_id"] == uid]
            last = (f"Last test: {mine[0]['score']} / {mine[0]['total']}" if mine else "No test yet")
            where = {"tuition": "Tuition", "college": "Not tuition student"}.get(prof.get("institution"), "Not set")
            items.append(_row(ft.Icons.PERSON, ACCENT, names.get(uid, "Unnamed"),
                              f"{where} · {prof.get('class_name') or 'No class'}",
                              f"{pdf_count} PDF(s) downloaded",
                              f"{len(mine)} test(s) done. {last}",
                              f"Last login: {_when(logins.get(uid)) or 'never'}"))
            if prof.get("disabled"):
                items.append(ft.Text("Access is OFF. This student cannot sign in.", color=RED, size=12))
            items.append(primary_button(
                "Restore access" if prof.get("disabled") else "Remove access",
                lambda e, u=uid, off=not prof.get("disabled"): set_access(u, off),
                icon=ft.Icons.PERSON_ADD if prof.get("disabled") else ft.Icons.PERSON_REMOVE))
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
            ok, detail = False, friendly(ex)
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
                key = storage.upload_avatar(avatar_chosen["path"], f"{session['uid']}.{avatar_chosen['ext']}")
            except Exception as ex:
                traceback.print_exc()
                msg.color = RED
                msg.value = f"Picture upload failed: {friendly(ex)}"
                page.update()
                return

        try:
            db.update("profiles", f"id=eq.{session['uid']}",
                      {"full_name": new_name, "avatar_key": key}, token)
        except Exception as ex:
            traceback.print_exc()
            msg.color = RED
            msg.value = f"Could not save profile: {friendly(ex)}"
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
            toast(page, "Password changed")
        except Exception as ex:
            msg.color = RED
            msg.value = friendly(ex)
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
        "Students": students_view,
        "Teachers": lambda: batch2.teachers_student(page, token),
        "Fees": lambda: batch2.fees_staff(page, token, show),
        "Tests": lambda: test_sets.teacher_tests(page, token, show),
        "Attendance": lambda: batch2.attendance_staff(page, token, show),
        "Timetable": lambda: batch2.timetable(page, token, not is_driver, show, session["uid"], session["name"]),
        "Videos": lambda: batch2.videos(page, token, not is_driver, show),
        "System": system_view,
        "Account": account_view,
    }
    options = DRIVER_SECTIONS if is_driver else TEACHER_SECTIONS

    def show(name):
        page.client_storage.set("teacher_tab", name)
        msg.value = ""
        body.controls = [ft.ProgressRing(color=ACCENT)]
        nav_holder.content = section_nav(options, show, selected=name)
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
        reveal_body(page, body)
        page.update()
        flush_reveals(page)

    refresh_header()
    page.add(header_holder, nav_holder, body)
    saved_tab = page.client_storage.get("teacher_tab")
    show(saved_tab if saved_tab in [n for n, _ in options] else "Notices")