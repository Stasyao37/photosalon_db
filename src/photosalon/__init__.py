import flet as ft

from .app import main as app_main


def main() -> None:
    ft.run(app_main)


run = main

__all__ = ["app_main", "main", "run"]
