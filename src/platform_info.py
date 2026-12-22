"""Host package, service and filesystem conventions shared by the GUI and helper."""

import os
import platform
import re
import shutil
from pathlib import Path


# Only consult system unit directories, never user configuration or PATH, to
# determine which versioned services the privileged helper may control.
UNIT_DIRS = tuple(Path(p) for p in (
    "/etc/systemd/system", "/usr/lib/systemd/system", "/lib/systemd/system",
))
FPM_UNIT = re.compile(r"php([0-9]{1,2})\.([0-9]{1,2})-fpm\.service")


def distro_family() -> str | None:
    """Use the host's os-release, including derivative distributions."""
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        return None
    for name in [release.get("ID", ""), *release.get("ID_LIKE", "").split()]:
        if name.lower() in {"arch", "cachyos", "manjaro", "endeavouros"}:
            return "arch"
        if name.lower() == "fedora":
            return "fedora"
        if name.lower() in {"debian", "ubuntu"}:
            return "debian"
    return None


def is_arch() -> bool:
    return distro_family() == "arch"


def is_debian() -> bool:
    return distro_family() == "debian"


def package_manager() -> str:
    return {"arch": "pacman", "debian": "apt-get", "fedora": "dnf"}[distro_family()]


def apache_service() -> str:
    return "apache2" if is_debian() else "httpd"


def apache_user() -> str:
    if is_debian():
        return "www-data"
    return "http" if is_arch() else "apache"


def apache_test_command() -> list[str]:
    # apache2ctl sources /etc/apache2/envvars before parsing Debian configs.
    return ["apache2ctl", "configtest"] if is_debian() else ["httpd", "-t"]


def apache_config_dir() -> str:
    if is_debian():
        return "/etc/apache2/sites-available"
    return "/etc/httpd/conf/extra" if is_arch() else "/etc/httpd/conf.d"


def config_prefix() -> str:
    # Keep sites and the existing httpd.conf IncludeOptional working in place.
    return "duckstack_" if is_debian() else "localstack_"


def apache_config_file(name: str) -> str:
    return os.path.join(apache_config_dir(), f"{config_prefix()}{name}.conf")


def log_dir() -> str:
    return "/var/log/apache2" if is_debian() else "/var/log/httpd"


def mysql_service() -> str:
    if is_debian():
        # MariaDB also provides mysql.service as an alias. Prefer the real unit
        # and never replace an existing MySQL installation with MariaDB.
        for name in ("mariadb", "mysql"):
            if any((directory / f"{name}.service").is_file() for directory in UNIT_DIRS):
                return name
        return "mariadb"
    return "mariadb" if is_arch() else "mysqld"


def mysql_client() -> str:
    return "mariadb" if mysql_service() == "mariadb" and shutil.which("mariadb") else "mysql"


def debian_fpm_version() -> str | None:
    """Select the newest installed FPM unit, even when stopped or just installed."""
    versions = set()
    for directory in UNIT_DIRS:
        for unit in directory.glob("php*-fpm.service"):
            match = FPM_UNIT.fullmatch(unit.name)
            if match and unit.is_file():
                versions.add(tuple(map(int, match.groups())))
    if not versions:
        return None
    major, minor = max(versions)
    return f"{major}.{minor}"


def php_fpm_service() -> str | None:
    if not is_debian():
        return "php-fpm"
    version = debian_fpm_version()
    return f"php{version}-fpm" if version else None


def php_conf_dir() -> str | None:
    if is_debian():
        version = debian_fpm_version()
        return f"/etc/php/{version}/fpm/conf.d" if version else None
    return "/etc/php/conf.d" if is_arch() else "/etc/php.d"


def php_fpm_socket() -> str | None:
    if is_debian():
        service = php_fpm_service()
        return f"/run/php/{service}.sock" if service else None
    candidates = (["/run/php-fpm/php-fpm.sock", "/run/php-fpm/www.sock"] if is_arch()
                  else ["/run/php-fpm/www.sock", "/var/run/php-fpm/www.sock"])
    return next((p for p in candidates if os.path.exists(p)), candidates[0])


def stack_units() -> tuple[str, ...]:
    """Resolve on demand: installing PHP-FPM can change the name at runtime."""
    return tuple(u for u in (apache_service(), php_fpm_service(), mysql_service()) if u)
