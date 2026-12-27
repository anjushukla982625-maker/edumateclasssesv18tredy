# screens/offline.py - shown when the phone has no internet connection.
import flet as ft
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
