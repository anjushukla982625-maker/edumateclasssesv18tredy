# screens/batch2.py - fees, timetable, attendance, and video library.
import datetime
import traceback
import flet as ft
from services import db
from screens.theme import card, field, primary_button, section_title, TEXT, MUTED, RED, ACCENT, FIELD

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ATTENDANCE_STATE = {"date": datetime.date.today().isoformat()}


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
    return ft.Text(f"Error: {str(ex)[:200]}", color=RED)


def _dropdown(label, options, width=360):
    return ft.Dropdown(
        label=label, width=width, border_radius=12, bgcolor=FIELD, color=TEXT,
        options=[ft.dropdown.Option(o) for o in options],
    )


# ---------- Timetable (teachers and drivers edit; students read) ----------
def timetable(page, token, can_edit, rerender):
    out = [section_title("Timetable")]
    if can_edit:
        day_dd = _dropdown("Day", DAYS)
        time_f = field("Start time, e.g. 10:00", width=360)
        subj_f = field("Subject", width=360)
        class_f = field("Class, e.g. Class 10", width=360)
        teacher_f = field("Teacher name", width=360)
        status = ft.Text(color=MUTED)

        def add(e):
            if not (day_dd.value and time_f.value and subj_f.value and class_f.value):
                status.color = RED
                status.value = "Fill in day, time, subject and class."
                page.update()
                return
            try:
                db.insert("timetable", {
                    "day": day_dd.value,
                    "start_time": time_f.value.strip(),
                    "subject": subj_f.value.strip(),
                    "class_name": class_f.value.strip(),
                    "teacher_name": teacher_f.value.strip(),
                }, token)
            except Exception as ex:
                status.color = RED
                status.value = f"Could not add: {ex}"
                page.update()
                return
            rerender("Timetable")

        out.append(card(
            section_title("Add a class"),
            day_dd, time_f, subj_f, class_f, teacher_f, status,
            primary_button("Add to timetable", add, icon=ft.Icons.ADD),
        ))

    try:
        rows = db.select("timetable",
                         "select=id,day,start_time,subject,class_name,teacher_name&order=start_time",
                         token)
    except Exception as ex:
        out.append(_err(ex))
        return out

    if not rows:
        out.append(ft.Text("No classes yet.", color=MUTED))
    for day in DAYS:
        day_rows = [r for r in rows if r["day"] == day]
        if not day_rows:
            continue
        items = []
        for r in day_rows:
            def delete(e, rid=r["id"]):
                try:
                    db.delete("timetable", f"id=eq.{rid}", token)
                except Exception:
                    traceback.print_exc()
                rerender("Timetable")

            trailing = (ft.IconButton(icon=ft.Icons.DELETE, icon_color=RED, on_click=delete)
                        if can_edit else None)
            items.append(_row(ft.Icons.SCHEDULE, ACCENT,
                              f"{r['start_time']}  {r['subject']}",
                              f"{r['class_name']}  ·  {r.get('teacher_name') or ''}",
                              trailing=trailing))
        out.append(card(section_title(day), *items))
    return out


# ---------- Fees ----------
def fees_staff(page, token, rerender):
    out = [section_title("Fees")]
    try:
        students = db.select("profiles", "select=id,full_name&role=eq.student&order=full_name", token)
        fees = db.select("fees", "select=id,student_id,month,amount,paid,paid_on&order=month.desc", token)
    except Exception as ex:
        return out + [_err(ex)]

    names = {s["id"]: (s.get("full_name") or "Unnamed") for s in students}
    student_dd = ft.Dropdown(
        label="Student", width=360, border_radius=12, bgcolor=FIELD, color=TEXT,
        options=[ft.dropdown.Option(key=s["id"], text=names[s["id"]]) for s in students],
    )
    month_f = field("Month, e.g. 2026-12", width=360)
    amount_f = field("Amount", width=360, keyboard_type=ft.KeyboardType.NUMBER)
    status = ft.Text(color=MUTED)

    def add(e):
        if not (student_dd.value and month_f.value and amount_f.value):
            status.color = RED
            status.value = "Choose a student and fill in month and amount."
            page.update()
            return
        try:
            amount = float(amount_f.value)
        except ValueError:
            status.color = RED
            status.value = "Amount must be a number."
            page.update()
            return
        try:
            db.insert("fees", {"student_id": student_dd.value, "month": month_f.value.strip(),
                               "amount": amount, "paid": False}, token)
        except Exception as ex:
            status.color = RED
            status.value = f"Could not save: {ex}"
            page.update()
            return
        rerender("Fees")

    out.append(card(
        section_title("Add fee"),
        student_dd, month_f, amount_f, status,
        primary_button("Save fee", add, icon=ft.Icons.PAYMENT),
    ))

    items = []
    for f in fees:
        def toggle(e, fid=f["id"], paid=f["paid"]):
            try:
                db.update("fees", f"id=eq.{fid}", {
                    "paid": not paid,
                    "paid_on": None if paid else datetime.date.today().isoformat(),
                }, token)
            except Exception:
                traceback.print_exc()
            rerender("Fees")

        items.append(_row(
            ft.Icons.CHECK_CIRCLE if f["paid"] else ft.Icons.HOURGLASS_EMPTY,
            ACCENT if f["paid"] else RED,
            f"{names.get(f['student_id'], 'Unknown')}  ·  {f['month']}",
            f"Amount {f['amount']}  ·  {'Paid' if f['paid'] else 'Due'}",
            trailing=ft.TextButton("Mark due" if f["paid"] else "Mark paid", on_click=toggle),
        ))
    out.append(card(section_title("Fee records"),
                    *(items or [ft.Text("No fees yet.", color=MUTED)])))
    return out


def fees_student(page, token, uid):
    out = [section_title("My fees")]
    try:
        fees = db.select("fees", f"select=month,amount,paid,paid_on&student_id=eq.{uid}&order=month.desc", token)
    except Exception as ex:
        return out + [_err(ex)]

    due = sum(f["amount"] for f in fees if not f["paid"])
    out.append(card(
        section_title("Balance"),
        ft.Text(f"Amount due: {due}", size=22, weight=ft.FontWeight.BOLD,
                color=RED if due else ACCENT),
    ))
    items = [
        _row(ft.Icons.CHECK_CIRCLE if f["paid"] else ft.Icons.HOURGLASS_EMPTY,
             ACCENT if f["paid"] else RED,
             f["month"],
             f"Amount {f['amount']}",
             f"Paid on {f['paid_on']}" if f["paid"] and f.get("paid_on") else "Due")
        for f in fees
    ]
    out.append(card(section_title("Payment history"),
                    *(items or [ft.Text("No fees yet.", color=MUTED)])))
    return out


# ---------- Attendance ----------
def attendance_staff(page, token, rerender):
    out = [section_title("Attendance")]
    try:
        students = db.select("profiles", "select=id,full_name&role=eq.student&order=full_name", token)
    except Exception as ex:
        return out + [_err(ex)]

    date_f = field("Date (YYYY-MM-DD)", width=360, value=ATTENDANCE_STATE["date"])
    class_f = field("Class, e.g. Class 10", width=360)

    def date_changed(e):
        ATTENDANCE_STATE["date"] = (date_f.value or "").strip()
        rerender("Attendance")

    date_f.on_submit = date_changed
    out.append(card(
        section_title("Choose the day"),
        date_f, class_f,
        ft.Text("Type the date and press Enter, then mark each student.", color=MUTED, size=12),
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
                                         "class_name": class_f.value.strip() or None,
                                         "status": value}, token)
            except Exception:
                traceback.print_exc()
            rerender("Attendance")
        return handler

    items = []
    for s in students:
        current = status_of.get(s["id"])
        buttons = ft.Row([
            ft.TextButton("Present", on_click=mark(s["id"], "present"),
                          style=ft.ButtonStyle(color=ACCENT if current == "present" else MUTED)),
            ft.TextButton("Absent", on_click=mark(s["id"], "absent"),
                          style=ft.ButtonStyle(color=RED if current == "absent" else MUTED)),
        ])
        items.append(_row(ft.Icons.PERSON, ACCENT, s.get("full_name") or "Unnamed",
                          f"Marked: {current.title() if current else 'not yet'}", trailing=buttons))
    out.append(card(section_title(f"Students on {day}"),
                    *(items or [ft.Text("No students yet.", color=MUTED)])))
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
                    *(items or [ft.Text("No records yet.", color=MUTED)])))
    return out


# ---------- Video library (links to YouTube unlisted videos) ----------
def videos(page, token, can_post, rerender):
    out = [section_title("Video lessons")]
    if can_post:
        title_f = field("Title", width=360)
        subj_f = field("Subject", width=360)
        url_f = field("YouTube link (unlisted)", width=360)
        status = ft.Text(color=MUTED)

        def add(e):
            if not (title_f.value and url_f.value):
                status.color = RED
                status.value = "Enter a title and a link."
                page.update()
                return
            try:
                db.insert("videos", {"title": title_f.value.strip(),
                                     "subject": subj_f.value.strip() or None,
                                     "url": url_f.value.strip()}, token)
            except Exception as ex:
                status.color = RED
                status.value = f"Could not add: {ex}"
                page.update()
                return
            rerender("Videos")

        out.append(card(section_title("Add a video"), title_f, subj_f, url_f, status,
                        primary_button("Add video", add, icon=ft.Icons.ADD)))

    try:
        rows = db.select("videos", "select=id,title,subject,url&order=created_at.desc", token)
    except Exception as ex:
        return out + [_err(ex)]

    items = []
    for v in rows:
        def open_video(e, url=v["url"]):
            page.launch_url(url)

        def delete(e, vid=v["id"]):
            try:
                db.delete("videos", f"id=eq.{vid}", token)
            except Exception:
                traceback.print_exc()
            rerender("Videos")

        buttons = [ft.IconButton(icon=ft.Icons.PLAY_ARROW, icon_color=ACCENT, on_click=open_video)]
        if can_post:
            buttons.append(ft.IconButton(icon=ft.Icons.DELETE, icon_color=RED, on_click=delete))
        items.append(_row(ft.Icons.VIDEO_LIBRARY, ACCENT, v["title"], v.get("subject") or "",
                          trailing=ft.Row(buttons, spacing=0)))
    out.append(card(section_title("Videos"),
                    *(items or [ft.Text("No videos yet.", color=MUTED)])))
    return out