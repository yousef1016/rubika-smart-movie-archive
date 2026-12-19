"""Entry point for the Rubika Smart Movie Archive desktop application."""

from src.gui import SmartArchiveApp


def main() -> None:
    app = SmartArchiveApp()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()


if __name__ == "__main__":
    main()
