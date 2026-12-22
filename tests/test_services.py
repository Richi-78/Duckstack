"""Service control tests: never run systemctl or request real privileges."""

import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from src import helper, privileged, services


def result(error=""):
    return subprocess.CompletedProcess([], int(bool(error)), stdout="", stderr=error)


class StackTests(unittest.TestCase):
    def setUp(self):
        self.units = self.enterContext(patch.object(
            services, "stack_units", return_value=("httpd", "php-fpm", "mariadb")
        ))
        self.systemctl = self.enterContext(patch(
            "subprocess.run", return_value=result("Interactive authentication required.")
        ))
        self.elevate = self.enterContext(patch.object(
            privileged, "run", return_value=(True, "", "")
        ))
        self.installed = self.enterContext(patch.object(services, "unit_installed", return_value=True))
        self.active = self.enterContext(patch.object(services, "unit_active", return_value=False))

    def test_start_requires_one_authorization_on_each_distro(self):
        for units in (("httpd", "php-fpm", "mariadb"), ("httpd", "php-fpm", "mysqld"),
                      ("apache2", "php8.2-fpm", "mariadb"), ("apache2", "php8.3-fpm", "mysql")):
            with self.subTest(units=units):
                self.units.return_value = units
                self.assertTrue(services.start_stack()[0])
                self.elevate.assert_called_once_with(["service", "--action", "start", "--unit", *units])
                self.elevate.reset_mock()
        for call in self.systemctl.call_args_list:
            self.assertIn("--no-ask-password", call.args[0])

    def test_stop_only_includes_active_services(self):
        self.active.side_effect = lambda unit: unit in ("httpd", "php-fpm")
        self.assertTrue(services.stop_stack()[0])
        self.elevate.assert_called_once_with(["service", "--action", "stop", "--unit", "httpd", "php-fpm"])

    def test_quit_never_stops_services_started_after_confirmation(self):
        self.active.return_value = True
        self.assertTrue(services.stop_stack(["httpd"])[0])
        self.elevate.assert_called_once_with(["service", "--action", "stop", "--unit", "httpd"])

    def test_no_work_does_not_prompt(self):
        self.assertTrue(services.stop_stack()[0])
        self.active.return_value = True
        self.assertTrue(services.start_stack()[0])
        self.installed.return_value = False
        self.assertTrue(services.stop_stack()[0])
        self.systemctl.assert_not_called()
        self.elevate.assert_not_called()

    def test_passwordless_control_does_not_use_helper(self):
        self.systemctl.return_value = result()
        self.assertTrue(services.start_stack()[0])
        self.assertEqual(self.systemctl.call_count, 3)
        self.elevate.assert_not_called()

    def test_only_authorization_failures_are_retried(self):
        self.systemctl.side_effect = [result("Bad Apache configuration"), result("Access denied"), result()]
        ok, message = services.start_stack()
        self.assertFalse(ok)
        self.assertIn("httpd: Bad Apache configuration", message)
        self.elevate.assert_called_once_with(["service", "--action", "start", "--unit", "php-fpm"])

    def test_cancellation_does_not_prompt_again(self):
        self.elevate.side_effect = privileged.PrivilegeError("Authentication cancelled.")
        self.assertEqual(services.start_stack(), (False, "Authentication cancelled."))
        self.elevate.assert_called_once()

    def test_enable_still_requires_helper(self):
        self.assertTrue(services.control("enable", "httpd")[0])
        self.systemctl.assert_not_called()
        self.elevate.assert_called_once_with(["service", "--action", "enable", "--unit", "httpd"])


class ServiceHelperTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(helper.host, "distro_family", return_value="arch"))

    def run_service(self, action, *units):
        args = helper.build_parser().parse_args(["service", "--action", action, "--unit", *units])
        return args.func(args)

    @patch("subprocess.run")
    def test_entire_batch_validated_before_first_change(self, systemctl):
        with self.assertRaises(helper.HelperError):
            self.run_service("start", "httpd", "unrelated")
        with self.assertRaises(helper.HelperError):
            self.run_service("invalid", "httpd")
        systemctl.assert_not_called()

    @patch("subprocess.run")
    def test_failed_service_does_not_block_others(self, systemctl):
        systemctl.side_effect = [result("Bad config"), result()]
        with redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(helper.HelperError, "httpd: Bad config"):
                self.run_service("start", "httpd", "php-fpm", "php-fpm")
        self.assertEqual(systemctl.call_count, 2)
        self.assertIn("php-fpm: start ok", output.getvalue())
