# screens/notices.py - notices from the database. Staff post and delete; students see
# general notices plus notices for their class.
import traceback
import flet as ft
from screens.theme import confirm
from services.messages import friendly
from services import db
from screens.theme import (empty_state, card, field, primary_button, section_title, TEXT, MUTED, RED,
                           ACCENT, PENDING, anim_box)


def _load(token):
    return db.select("notices",
                     "select=id,title,body,class_name,audience,created_at&order=created_at.desc", token)


def notices_view(page, token, uid, can_post, rerender, class_name=None, institution=None):
    controls = [ft.Text("Notices", size=18, weight=ft.FontWeight.BOLD, color=TEXT)]

    if can_post:
        title_f = field("Notice title")
        text_f = field("Notice text", multiline=True, min_lines=2)
        class_f = field("For class, e.g. Class 10 (empty = everyone)")
        audience_f = ft.Dropdown(
            label="Who should see it", value="all", border_radius=10,
            options=[ft.dropdown.Option(key="all", text="Everyone"),
                     ft.dropdown.Option(key="tuition", text="Tuition students only"),
                     ft.dropdown.Option(key="college", text="Not tuition students only")],
        )
        status = ft.Text(color=MUTED)

        def post(e):
            if not (title_f.value or "").strip():
                status.color = RED
                status.value = "Enter a title."
                page.update()
                return
            try:
                db.insert("notices", {
                    "title": title_f.value.strip(),
                    "body": (text_f.value or "").strip(),
                    "class_name": (class_f.value or "").strip() or None,
                    "audience": audience_f.value or "all",
                    "posted_by": uid,
                }, token)
            except Exception as ex:
                traceback.print_exc()
                status.color = RED
                status.value = f"Could not post: {friendly(ex)}"
                page.update()
                return
            rerender("Notices")

        controls.append(card(
            section_title("Post a notice"),
            title_f, text_f, class_f, audience_f, status,
            primary_button("Post notice", post, icon=ft.Icons.CAMPAIGN),
        ))

    controls.append(primary_button("Refresh", lambda e: rerender("Notices"), icon=ft.Icons.REFRESH))

    try:
        rows = _load(token)
    except Exception as ex:
        traceback.print_exc()
        controls.append(ft.Text(f"Could not load notices: {friendly(ex)}", color=RED))
        return controls

    def for_me(n):
        audience = n.get("audience") or "all"
        return audience == "all" or audience == institution

    visible = rows if can_post else [
        n for n in rows
        if for_me(n) and (not n.get("class_name") or n.get("class_name") == class_name)
    ]
    if not visible:
        controls.append(empty_state("No notices yet.", ft.Icons.CAMPAIGN))

    for n in visible:
        def delete(e, nid=n["id"]):
            try:
                if not db.delete("notices", f"id=eq.{nid}", token):
                    raise ValueError("You can't delete this notice, or it is already gone.")
            except Exception as ex:
                traceback.print_exc()
                page.open(ft.SnackBar(ft.Text(f"Not deleted: {friendly(ex)}")))
                return
            rerender("Notices")

        footer = [ft.Text((n.get("created_at") or "")[:10], size=11, color=MUTED)]
        if n.get("class_name"):
            footer.append(ft.Text(f"For: {n['class_name']}", size=11, color=ACCENT))
        if n.get("audience") in ("tuition", "college"):
            label = "Tuition only" if n["audience"] == "tuition" else "Not tuition only"
            footer.append(ft.Text(label, size=11, color=ACCENT))
        if can_post:
            footer.append(ft.IconButton(icon=ft.Icons.DELETE, icon_color=RED,
                                        tooltip="Delete notice", on_click=lambda e, nid=n["id"]: confirm(page, "Delete this notice?", "Students will no longer see it.", lambda: delete(e, nid))))

        body = card(
            ft.Text(n.get("title") or "", size=16, weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text(n.get("body") or "", color=MUTED),
            ft.Row(footer, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        )
        box = anim_box(body, dy=-1.2, opacity=0)   # slides down
        PENDING.append(box)
        controls.append(box)
    return controls
