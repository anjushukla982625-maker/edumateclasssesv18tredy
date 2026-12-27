# screens/offline.py - shown when the phone has no internet connection.
import flet as ft
from services import db
from screens.theme import TEXT, MUTED, RED


def offline_view(page, retry):
    page.clean()
    page.add(ft.Column(
        [
            ft.Icon(ft.Icons.WIFI_OFF, size=64, color=RED),
            ft.Text("No internet connection", size=22, weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text("Connect to Wi-Fi or mobile data, then tap Try again.",
                    color=MUTED, text_align=ft.TextAlign.CENTER),
            ft.ElevatedButton("Try again", icon=ft.Icons.REFRESH, on_click=lambda e: retry()),
        ],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=16,
    ))
    page.update()
    rows = [("Saved notice", " | ".join(str(v) for k, v in n.items()
             if v and k != "id" and not k.endswith(("_id", "_by", "_at")))) for n in db.saved("notices")[:10]]
    rows += [("Saved class", f"{c.get('day', '')} {c.get('start_time', '')} {c.get('subject', '')} {c.get('class_name') or ''}")
             for c in db.saved("subjects")[:30]]
    for kind, text in rows:
        page.add(ft.Text(f"{kind}: {text}", color=TEXT))
    page.scroll = ft.ScrollMode.AUTO
    page.update()
