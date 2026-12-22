"""Exercise the Debian backend without touching any host services or configs."""

import argparse
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from src import helper, platform_info as host, services
from src.detector import SystemDetector
from src.installer import PackageInstaller


def result(stdout="", error=""):
    return subprocess.CompletedProcess([], int(bool(error)), stdout, error)


class DebianTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("platform.freedesktop_os_release", return_value={"ID": "ubuntu"}))
        self.enterContext(patch.object(host, "UNIT_DIRS", (self.base,)))
        self.run = self.enterContext(patch("subprocess.run", return_value=result()))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enabled = self.base / "sites-enabled"
        self.enabled.mkdir()
        self.enterContext(patch.object(helper, "DEBIAN_ENABLED_DIR", str(self.enabled)))
        self.enterContext(patch.object(host, "apache_config_dir", return_value=str(self.base)))

    def install_fpm(self, version="8.3"):
        (self.base / f"php{version}-fpm.service").touch()

    def test_service_detection_updates_without_a_restart(self):
        self.assertEqual(host.package_manager(), "apt-get")
        self.assertEqual(host.apache_user(), "www-data")
        self.assertEqual(host.stack_units(), ("apache2", "mariadb"))
        self.assertIsNone(host.php_conf_dir())
        self.assertIsNone(host.php_fpm_socket())
        self.install_fpm("8.9")
        self.install_fpm("8.10")
        self.install_fpm("99.2-malicious")
        (self.base / "mysql.service").touch()
        self.assertEqual(host.stack_units(), ("apache2", "php8.10-fpm", "mysql"))
        self.assertEqual(host.php_conf_dir(), "/etc/php/8.10/fpm/conf.d")
        self.assertEqual(host.php_fpm_socket(), "/run/php/php8.10-fpm.sock")
        (self.base / "mariadb.service").touch()
        self.assertEqual(host.mysql_service(), "mariadb")

    def test_dpkg_residual_config_is_not_an_installed_package(self):
        with patch("shutil.which", return_value="/usr/bin/dpkg-query"):
            self.run.return_value = result("config-files\t1.2")
            self.assertEqual(SystemDetector._query_package("apache2"), (False, ""))
            self.run.return_value = result("installed\t2.4.62-1")
            self.assertEqual(SystemDetector._query_package("apache2"), (True, "2.4.62-1"))
        self.assertEqual(self.run.call_args.args[0][0], "dpkg-query")

    def test_apt_packages_match_installed_fpm_and_existing_mysql(self):
        keys = ["apache", "php_cli", "php_fpm", "mysql", "sqlite", "php_sqlite", "php_mysql", "acl"]
        _, plan = PackageInstaller.install_packages(keys, dry_run=True)
        self.assertIn("apache2, php-cli, php-fpm, mariadb-server, sqlite3, php-sqlite3, php-mysql, acl", plan)
        self.install_fpm()
        (self.base / "mysql.service").touch()
        _, plan = PackageInstaller.install_packages(keys, dry_run=True)
        self.assertIn("php8.3-cli, php8.3-fpm, mysql-server", plan)
        self.assertIn("php8.3-sqlite3, php8.3-mysql", plan)
        self.assertNotIn("mariadb", plan)

    def test_apt_noninteractive_no_removals(self):
        helper.cmd_install_packages(argparse.Namespace(packages=["acl"]))
        self.run.assert_called_once()
        self.assertEqual(self.run.call_args.args[0], ["apt-get", "install", "-y", "--no-remove", "acl"])
        self.assertEqual(self.run.call_args.kwargs["env"]["DEBIAN_FRONTEND"], "noninteractive")
        with self.assertRaises(helper.HelperError):
            helper.cmd_install_packages(argparse.Namespace(packages=["apache2-"]))

    def test_unauthorized_unit_rejected_and_rule_uses_exact_version(self):
        self.install_fpm()
        with self.assertRaises(helper.HelperError):
            helper.cmd_service(argparse.Namespace(action="start", units=["apache2", "php8.1-fpm"]))
        self.run.assert_not_called()
        rule = self.base / "test.rules"
        with (patch.object(helper, "POLKIT_RULES_DIR", self.base),
              patch.object(helper, "POLKIT_RULE_FILE", str(rule)),
              patch.object(helper, "_invoking_user", return_value="tester")):
            helper.cmd_install_service_rule(None)
        text = rule.read_text()
        for unit in services.stack_units():
            self.assertIn(f'"{unit}.service"', text)
        self.assertNotIn("*", text)
        self.assertNotIn("httpd.service", text)

    def test_virtual_host_enable_and_remove(self):
        self.install_fpm()
        site = Path(helper.write_vhost("demo", "demo.local", str(self.base)))
        link = self.enabled / site.name
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), site)
        self.assertIn("/run/php/php8.3-fpm.sock", site.read_text())
        self.assertIn("/var/log/apache2/demo.local_error.log", site.read_text())
        self.assertEqual(self.run.call_args_list[0].args[0][:2], ["a2enmod", "proxy_fcgi"])
        self.assertEqual(self.run.call_args.args[0], ["apache2ctl", "configtest"])
        helper.remove_vhost("demo")
        self.assertFalse(site.exists() or link.is_symlink())

    def test_invalid_virtual_host_rolls_back_both_paths(self):
        self.install_fpm()
        self.run.side_effect = [result(), result(error="invalid syntax")]
        with self.assertRaisesRegex(helper.HelperError, "rolled back"):
            helper.write_vhost("demo", "demo.local", str(self.base))
        self.assertFalse((self.base / "duckstack_demo.conf").exists())
        self.assertEqual(list(self.enabled.iterdir()), [])

    def test_existing_unmanaged_site_is_preserved(self):
        self.install_fpm()
        unrelated = self.enabled / "duckstack_demo.conf"
        unrelated.write_text("hands off")
        with self.assertRaises(helper.HelperError):
            helper.write_vhost("demo", "demo.local", str(self.base))
        self.assertEqual(unrelated.read_text(), "hands off")
        self.run.assert_not_called()

    def test_upload_limits_target_running_fpm(self):
        self.install_fpm()
        self.run.return_value = result("active\n")
        with patch.object(host, "php_conf_dir", return_value=str(self.base)):
            helper._configure_php_uploads()
        self.assertTrue((self.base / "99-duckstack-uploads.ini").exists())
        self.assertEqual(self.run.call_args.args[0], ["systemctl", "reload", "php8.3-fpm"])

    def test_mariadb_client_with_no_mysql_alias(self):
        self.run.side_effect = [result("active"), result()]
        with patch("shutil.which", return_value="/usr/bin/mariadb"):
            helper.create_mysql_database("demo", "demo", "testonly")
        self.assertEqual(self.run.call_args.args[0], ["mariadb"])
