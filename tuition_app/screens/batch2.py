# screens/batch2.py - timetable, fees, attendance (by class), videos, and teachers (with photos).
import datetime
import traceback
import uuid
import flet as ft
from screens.theme import confirm, toast
from services.messages import friendly
from services import db, storage
from screens.theme import (empty_state, card, field, primary_button, section_title, avatar_widget,
                           TEXT, MUTED, RED, ACCENT, FIELD, WARNING_BG, WARNING_TEXT)

def _today():
    return datetime.date.today().isoformat()


ATTENDANCE_STATE = {"date": _today(), "class": None}


VIDEO_TYPES = ["mp4", "m4v", "mov", "webm"]


def _row(icon, color, title, *lines, trailing=None):
    return ft.Container(
        padding=10,
        border_radius=10,
        bgcolor=FIELD,
        content=ft.Row([
            ft.Icon(icon, color=color),
            ft.Column(
                [ft.Text(title, weight=ft.FontWeight.BOLD, color=TEXT)]
                + [ft.Text(line, size=12, color=MUTED) for line in lines],
                spacing=2,
                expand=True,
            ),
            trailing if trailing else ft.Container(),
        ]),
    )


def _err(ex):
    traceback.print_exc()
    return ft.Text(f"Error: {friendly(ex)}", color=RED)


def _warning_note(text):
    return ft.Container(
        padding=10,
        border_radius=10,
        bgcolor=WARNING_BG,
        content=ft.Row([
            ft.Icon(ft.Icons.WARNING_AMBER, color=WARNING_TEXT),
            ft.Text(text, color=WARNING_TEXT, size=13, expand=True),
        ]),
    )


# ---------- Teachers (students see photo, name and subjects) ----------
def teachers_student(page, token):
    out = [section_title("Teachers")]
    try:
        teachers = db.select("profiles", "select=id,full_name,avatar_key&role=eq.teacher&order=full_name", token)
        subjects = db.select("subjects", "select=subject,class_name,day,start_time,teacher_id", token)
    except Exception as ex:
        return out + [_err(ex)]

    if not teachers:
        out.append(empty_state("No teachers yet.", ft.Icons.GROUP))
        return out

    for t in teachers:
        url = None
        if t.get("avatar_key"):
            try:
                url = storage.get_download_link(t["avatar_key"])
            except Exception:
                traceback.print_exc()
                url = None

        mine = [s for s in subjects if s.get("teacher_id") == t["id"]]
        lines = [
            f"{s['subject']}  ·  {s.get('class_name') or ''}  ·  "
            f"{s.get('day') or 'day not set'} {s.get('start_time') or ''}".strip()
            for s in mine
        ] or ["No subjects added yet."]

        out.append(card(
            ft.Row([
                avatar_widget(url, 64),
                ft.Column([
                    ft.Text(t.get("full_name") or "Teacher", size=18,
                            weight=ft.FontWeight.BOLD, color=TEXT),
                    ft.Text("Teacher", size=12, color=MUTED),
                ], spacing=2),
            ], spacing=14),
            ft.Text("Subjects", size=13, weight=ft.FontWeight.BOLD, color=ACCENT),
            *[ft.Text(line, color=TEXT) for line in lines],
        ))
    return out


# ---------- Attendance (filtered by class) ----------
def attendance_staff(page, token, rerender):
    if ATTENDANCE_STATE.get("date") != _today():
        ATTENDANCE_STATE["date"] = _today()
    out = [section_title("Attendance")]
    try:
        students = db.select("profiles",
                             "select=id,full_name,class_name&role=eq.student&order=full_name", token)
    except Exception as ex:
        return out + [_err(ex)]

    classes = sorted({s["class_name"] for s in students if s.get("class_name")})
    if not classes:
        out.append(card(section_title("Attendance"),
                        ft.Text("No student has a class yet. Ask the admin to assign a class.",
                                color=MUTED)))
        return out

    chosen_class = ATTENDANCE_STATE.get("class")
    if chosen_class not in classes:
        chosen_class = classes[0]
        ATTENDANCE_STATE["class"] = chosen_class

    def class_changed(e):
        ATTENDANCE_STATE["class"] = class_dd.value
        rerender("Attendance")

    class_dd = ft.Dropdown(
        label="Class", border_radius=12, bgcolor=FIELD, color=TEXT, value=chosen_class,
        options=[ft.dropdown.Option(c) for c in classes], on_change=class_changed,
    )
    date_f = field("Date (YYYY-MM-DD)", value=ATTENDANCE_STATE["date"])

    def date_changed(e):
        ATTENDANCE_STATE["date"] = (date_f.value or "").strip()
        rerender("Attendance")

    date_f.on_submit = date_changed
    out.append(card(
        section_title("Choose the class and day"),
        class_dd, date_f,
        ft.Text("Pick the class, type the date and press Enter, then mark each student.",
                color=MUTED, size=12),
    ))

    day = ATTENDANCE_STATE["date"]
    try:
        marks = db.select("attendance", f"select=student_id,status&class_date=eq.{day}", token)
    except Exception as ex:
        return out + [_err(ex)]
    status_of = {m["student_id"]: m["status"] for m in marks}

    def mark(sid, value):
        def handler(e):
            try:
                db.delete("attendance", f"student_id=eq.{sid}&class_date=eq.{day}", token)
                db.insert("attendance", {"student_id": sid, "class_date": day,
                                         "class_name": chosen_class, "status": value}, token)
            except Exception:
                traceback.print_exc()
            rerender("Attendance")
        return handler

    class_students = [s for s in students if s.get("class_name") == chosen_class]
    items = []
    for s in class_students:
        current = status_of.get(s["id"])
        buttons = ft.Row([
            ft.TextButton("Present", on_click=mark(s["id"], "present"),
                          style=ft.ButtonStyle(color=ACCENT if current == "present" else MUTED)),
            ft.TextButton("Absent", on_click=mark(s["id"], "absent"),
                          style=ft.ButtonStyle(color=RED if current == "absent" else MUTED)),
        ])
        items.append(_row(ft.Icons.PERSON, ACCENT, s.get("full_name") or "Unnamed",
                          f"Marked: {current.title() if current else 'not yet'}", trailing=buttons))
    out.append(card(section_title(f"{chosen_class} on {day}"),
                    *(items or [empty_state("No students in this class.", ft.Icons.PEOPLE)])))
    return out


def attendance_student(page, token, uid):
    out = [section_title("My attendance")]
    try:
        rows = db.select("attendance",
                         f"select=class_date,status,class_name&student_id=eq.{uid}&order=class_date.desc",
                         token)
    except Exception as ex:
        return out + [_err(ex)]

    present = sum(1 for r in rows if r["status"] == "present")
    pct = round(100 * present / len(rows)) if rows else 0
    out.append(card(section_title("Summary"),
                    ft.Text(f"Present {present} of {len(rows)} classes ({pct}%)", color=TEXT)))
    items = [
        _row(ft.Icons.CHECK_CIRCLE if r["status"] == "present" else ft.Icons.CANCEL,
             ACCENT if r["status"] == "present" else RED,
             r["class_date"], r.get("class_name") or "", r["status"].title())
        for r in rows
    ]
    out.append(card(section_title("Records"),
                    *(items or [empty_state("No records yet.", ft.Icons.EVENT_NOTE)])))
    return out


# ---------- Video library (videos uploaded to Backblaze) ----------
def videos(page, token, can_post, rerender):
    out = [section_title("Video lessons")]

    if can_post:
        # Keep only one video file picker on the page.
        for c in [c for c in page.overlay if getattr(c, "data", None) == "video_picker"]:
            page.overlay.remove(c)
        picked = {"path": None, "name": None}
        status = ft.Text(color=MUTED)

        def on_pick(ev):
            if not ev.files:
                picked["path"] = None
                status.color = RED
                status.value = "No video was selected. Tap Choose video file and pick one."
                page.update()
                return
            f = ev.files[0]
            if not f.path:
                picked["path"] = None
                status.color = RED
                status.value = "Uploads work in the Android app. Open it on your phone to upload."
                page.update()
                return
            picked["path"] = f.path
            picked["name"] = f.name
            status.color = TEXT
            status.value = f"Selected: {f.name}"
            page.update()

        picker = ft.FilePicker(on_result=on_pick)
        picker.data = "video_picker"
        page.overlay.append(picker)

        title_f = field("Title")
        subj_f = field("Subject")

        def upload(e):
            if not picked["path"]:
                status.color = RED
                status.value = "No video to upload. Tap Choose video file and pick one first."
                page.update()
                return
            if not (title_f.value or "").strip():
                status.color = RED
                status.value = "Enter a title for this video."
                page.update()
                return
            ext = picked["name"].rsplit(".", 1)[-1].lower()
            if ext not in VIDEO_TYPES:
                status.color = RED
                status.value = "Use an mp4, mov, m4v or webm file."
                page.update()
                return
            status.color = MUTED
            status.value = "Uploading video... this can take a few minutes."
            page.update()
            try:
                storage.upload_material(picked["path"], "videos", f"{uuid.uuid4().hex}.{ext}",
                                        kind="video", title=title_f.value.strip(),
                                        subject=subj_f.value.strip() or None)
            except Exception as ex:
                traceback.print_exc()
                status.color = RED
                status.value = f"Upload failed: {friendly(ex)}"
                page.update()
                return
            toast(page, "Video uploaded")
            rerender("Videos")

        out.append(card(
            section_title("Upload a video"),
            _warning_note("Convert to MP4 before uploading. Other formats may not play on phones."),
            title_f, subj_f,
            primary_button("Choose video file", lambda e: picker.pick_files(
                allow_multiple=False, allowed_extensions=VIDEO_TYPES), icon=ft.Icons.VIDEO_FILE),
            status,
            primary_button("Upload video", upload, icon=ft.Icons.UPLOAD_FILE),
        ))

    try:
        rows = db.select("videos", "select=id,title,subject,url,b2_key&order=created_at.desc", token)
    except Exception as ex:
        return out + [_err(ex)]

    items = []
    for v in rows:
        def open_video(e, key=v.get("b2_key"), url=v.get("url")):
            try:
                page.launch_url(storage.get_download_link(key) if key else url)
            except Exception:
                traceback.print_exc()

        def delete(e, vid=v["id"]):
            try:
                storage.delete_material("videos", vid)
            except Exception as ex:
                traceback.print_exc()
                if can_post:
                    status.color = RED
                    status.value = f"Delete failed: {friendly(ex)}"
                    page.update()
                    return
            rerender("Videos")

        buttons = [ft.IconButton(icon=ft.Icons.PLAY_ARROW, icon_color=ACCENT,
                                 tooltip="Play", on_click=open_video)]
        if can_post:
            buttons.append(ft.IconButton(icon=ft.Icons.DELETE, icon_color=RED,
                                         tooltip="Delete", on_click=lambda e, vid=v["id"]: confirm(page, "Delete this video?", "Students will no longer see it.", lambda: delete(e, vid))))
        items.append(_row(ft.Icons.VIDEO_LIBRARY, ACCENT, v["title"], v.get("subject") or "",
                          trailing=ft.Row(buttons, spacing=0)))
    out.append(card(section_title("Videos"),
                    *(items or [empty_state("No videos yet.", ft.Icons.VIDEO_LIBRARY)]),
                    primary_button("Refresh", lambda e: rerender("Videos"), icon=ft.Icons.REFRESH)))
    return out