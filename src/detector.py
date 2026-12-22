"""Detect the native packages, PHP modules and systemd services used by DuckStack."""

import subprocess
import shutil
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from src import platform_info as host


class PackageStatus(Enum):
    INSTALLED = "installed"
    NOT_INSTALLED = "not installed"
    PARTIAL = "partially installed"


@dataclass
class PackageInfo:
    name: str
    status: PackageStatus
    version: Optional[str] = None
    service_name: Optional[str] = None


class SystemDetector:
    """Detect installed packages and services using the host's package format."""

    RPM_PACKAGES = {
        "apache": ("httpd", "httpd", "Apache Web Server"),
        "php_cli": ("php-cli", None, "PHP Command Line Interface"),
        "php_fpm": ("php-fpm", "php-fpm", "PHP-FPM (FastCGI Process Manager)"),
        "mysql": ("mysql-server", "mysqld", "MariaDB/MySQL Database Server"),
        "sqlite": ("sqlite", None, "SQLite (embedded, no service)"),
    }
    ARCH_PACKAGES = {
        "apache": ("apache", "httpd", "Apache Web Server"),
        "php_cli": ("php", None, "PHP Command Line Interface"),
        "php_fpm": ("php-fpm", "php-fpm", "PHP-FPM (FastCGI Process Manager)"),
        "mysql": ("mariadb", "mariadb", "MariaDB Database Server"),
        "sqlite": ("sqlite", None, "SQLite (embedded, no service)"),
    }
    DEBIAN_EXTENSIONS = {
        "php_mysql": "mysql", "php_gd": "gd", "php_curl": "curl", "php_xml": "xml",
        "php_mbstring": "mbstring", "php_zip": "zip", "php_sqlite": "sqlite3",
    }
    PHP_EXTENSIONS = {
        "php_mysql": ("mysqli", None),
        "php_pdo": ("PDO", None),
        "php_gd": ("gd", "php-gd"),
        "php_curl": ("curl", None),
        "php_xml": ("xml", None),
        "php_mbstring": ("mbstring", None),
        "php_json": ("json", None),
        "php_zip": ("zip", None),
        "php_sqlite": ("pdo_sqlite", "php-sqlite"),
    }
    DESCRIPTIONS = {
        "php_mysql": "PHP MySQL Driver", "php_pdo": "PHP PDO Extension",
        "php_gd": "PHP GD Extension (image handling)", "php_curl": "PHP cURL Extension",
        "php_xml": "PHP XML Extension", "php_mbstring": "PHP Mbstring Extension",
        "php_json": "PHP JSON Extension", "php_zip": "PHP ZIP Extension",
        "php_sqlite": "PHP SQLite Extension",
    }
    PACKAGES: dict[str, dict] = {}

    @classmethod
    def _build_packages(cls):
        packages = cls.ARCH_PACKAGES if host.is_arch() else cls.RPM_PACKAGES
        extensions = {}
        if host.is_debian():
            # Before installation use Debian's defaults; afterwards match the
            # installed FPM version even when the metapackage isn't installed.
            fpm = host.php_fpm_service()
            php = fpm.removesuffix("-fpm") if fpm else "php"
            db = host.mysql_service()
            packages = {
                "apache": ("apache2", "apache2", "Apache Web Server"),
                "php_cli": (f"{php}-cli", None, "PHP Command Line Interface"),
                "php_fpm": (f"{php}-fpm", fpm, "PHP-FPM (FastCGI Process Manager)"),
                "mysql": (f"{db}-server", db, "MariaDB/MySQL Database Server"),
                "sqlite": ("sqlite3", None, "SQLite (embedded, no service)"),
                "acl": ("acl", None, "Filesystem access control lists"),
            }
            extensions = {key: f"{php}-{suffix}" for key, suffix in cls.DEBIAN_EXTENSIONS.items()}
        elif host.is_arch():
            extensions = {key: pkg for key, (_, pkg) in cls.PHP_EXTENSIONS.items()}

        result = {}
        for key, (package, service, desc) in packages.items():
            result[key] = {"package": package, "service": service, "description": desc, "_type": "system"}
        for key, (module, _) in cls.PHP_EXTENSIONS.items():
            result[key] = {"package": extensions.get(key), "service": None,
                           "description": cls.DESCRIPTIONS[key], "_type": "php_ext", "php_module": module}
        cls.PACKAGES = result

    @classmethod
    def _get_php_modules(cls) -> set[str]:
        php = "php"
        if host.is_debian() and (version := host.debian_fpm_version()):
            php = f"php{version}"
        try:
            result = subprocess.run([php, "-m"], capture_output=True, text=True)
        except FileNotFoundError:
            return set()
        return {m.strip().lower() for m in result.stdout.splitlines()} if result.returncode == 0 else set()

    @classmethod
    def _query_package(cls, package: str) -> tuple[bool, str]:
        if host.is_debian():
            if not shutil.which("dpkg-query"):
                return False, ""
            result = subprocess.run(
                ["dpkg-query", "-W", "-f=${db:Status-Status}\\t${Version}", package],
                capture_output=True, text=True,
            )
            status, _, version = result.stdout.strip().partition("\t")
            if result.returncode or status != "installed":
                return False, ""
            return True, version
        command = ["pacman", "-Q", package] if host.is_arch() else ["rpm", "-q", package]
        if not shutil.which(command[0]):
            return False, ""
        result = subprocess.run(command, capture_output=True, text=True)
        return result.returncode == 0, result.stdout.strip().split()[-1] if result.returncode == 0 and result.stdout.strip() else ""

    @classmethod
    def check_all(cls) -> dict[str, PackageInfo]:
        cls._build_packages()
        modules = cls._get_php_modules()
        results = {}
        for key, info in cls.PACKAGES.items():
            if info["_type"] == "php_ext":
                installed = info["php_module"].lower() in modules
                version = ""
            else:
                installed, version = cls._query_package(info["package"])
            results[key] = PackageInfo(info["description"], PackageStatus.INSTALLED if installed else PackageStatus.NOT_INSTALLED,
                                       version or None, info["service"])
        return results

    @classmethod
    def check_package(cls, pkg_name: str) -> PackageInfo:
        return cls.check_all().get(pkg_name, PackageInfo(pkg_name, PackageStatus.NOT_INSTALLED))

    @classmethod
    def check_service(cls, service_name: str | None) -> tuple[bool, bool]:
        if not service_name:
            return False, False
        active = subprocess.run(["systemctl", "is-active", service_name], capture_output=True, text=True).stdout.strip() == "active"
        units = subprocess.run(["systemctl", "list-unit-files", f"{service_name}.service"], capture_output=True, text=True).stdout
        return f"{service_name}.service" in units, active

    @classmethod
    def check_ports(cls, ports: list[int]) -> dict[int, bool]:
        result = subprocess.run(["ss", "-tlnp"], capture_output=True, text=True)
        return {port: f":{port}" in result.stdout for port in ports}

    @classmethod
    def get_required_for_project(cls, use_mysql: bool = False) -> list[str]:
        required = ["apache", "php_cli", "php_fpm"]
        if host.is_debian():
            required.append("acl")
        required.extend(["mysql", "php_mysql"] if use_mysql else ["sqlite", "php_sqlite"])
        return required

    @classmethod
    def print_status(cls, results: dict[str, PackageInfo] = None):
        results = results or cls.check_all()
        print("\n" + "=" * 60 + "\n  DuckStack - System Package Status\n" + "=" * 60)
        for name, info in results.items():
            icon = "✓" if info.status == PackageStatus.INSTALLED else "✗"
            print(f"  [{icon}] {name}" + (f" (v{info.version})" if info.version else ""))
        print("=" * 60 + "\n")
