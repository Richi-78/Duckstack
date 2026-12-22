"""Quit decisions should never stop unconfirmed services or discard a cancellation."""

import unittest
from unittest.mock import Mock, patch

from src import services

try:
    from src.ui import DuckStackApp
except ModuleNotFoundError as exc:
    if exc.name not in ("tkinter", "_tkinter"):
        raise
    DuckStackApp = None


@unittest.skipIf(DuckStackApp is None, "tkinter is not installed")
class QuitTests(unittest.TestCase):
    def setUp(self):
        self.app = Mock()
        self.enterContext(patch.object(services, "get_auto_stop", return_value=True))
        self.enterContext(patch.object(services, "installed_stack_units",
                                      return_value=["apache2", "php8.3-fpm", "mariadb"]))
        self.enterContext(patch.object(services, "unit_active", side_effect=lambda u: u != "mariadb"))
        self.stop = self.enterContext(patch.object(services, "stop_stack", return_value=(True, "OK")))

    def test_cancel_keeps_window_open(self):
        self.app._ask_stop_services.return_value = None
        DuckStackApp._on_quit(self.app)
        self.stop.assert_not_called()
        self.app.root.destroy.assert_not_called()

    def test_leave_running(self):
        self.app._ask_stop_services.return_value = False
        DuckStackApp._on_quit(self.app)
        self.stop.assert_not_called()
        self.app.root.destroy.assert_called_once()

    def test_stop_and_quit(self):
        self.app._ask_stop_services.return_value = True
        DuckStackApp._on_quit(self.app)
        self.app._ask_stop_services.assert_called_once_with(["apache2", "php8.3-fpm"])
        self.stop.assert_called_once_with(["apache2", "php8.3-fpm"])
        self.app.root.destroy.assert_called_once()

    def test_failed_stop_keeps_window_open(self):
        self.app._ask_stop_services.return_value = True
        self.stop.return_value = (False, "Authentication cancelled.")
        DuckStackApp._on_quit(self.app)
        self.app._toast.assert_called_once_with("Authentication cancelled.", "warn")
        self.app.root.destroy.assert_not_called()
