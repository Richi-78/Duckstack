"""
DuckStack service session management.

DuckStack treats Apache, PHP-FPM and the MySQL-compatible server as a stack
that exists while the application is open:

  * "auto-start" brings the stack up when DuckStack launches; on quit the
    user is asked whether to take it down again;
  * start/stop/restart/reload use any existing polkit authorization without
    prompting. One privileged helper call covers all units that need it.

The polkit rule is deliberately narrow: one user, exact stack units, four verbs.
"""

import os
import subprocess

from src import privileged, settings
from src.platform_info import stack_units

DIRECT_VERBS = ("start", "stop", "restart", "reload")

_AUTO_START_KEY = "auto_start_services"
_AUTO_STOP_KEY = "auto_stop_services"


# ---------------------------------------------------------------- polkit rule

def install_rule() -> tuple[bool, str]:
    """Install the passwordless-control polkit rule (one pkexec prompt)."""
    try:
        ok, out, err = privileged.run(["install-service-rule"])
    except privileged.PrivilegeError as exc:
        return False, str(exc)
    return ok, out if ok else (err or "Could not install the polkit rule")


def remove_rule() -> tuple[bool, str]:
    try:
        ok, out, err = privileged.run(["remove-service-rule"])
    except privileged.PrivilegeError as exc:
        return False, str(exc)
    return ok, out if ok else (err or "Could not remove the polkit rule")


# ---------------------------------------------------------------- unit state

def unit_installed(unit: str) -> bool:
    r = subprocess.run(
        ["systemctl", "list-unit-files", f"{unit}.service"],
        capture_output=True, text=True,
    )
    return f"{unit}.service" in r.stdout


def unit_active(unit: str) -> bool:
    r = subprocess.run(
        ["systemctl", "is-active", unit], capture_output=True, text=True
    )
    return r.stdout.strip() == "active"


def installed_stack_units() -> list[str]:
    return [u for u in stack_units() if unit_installed(u)]


# ---------------------------------------------------------------- control

def _control_units(action: str, units: list[str]) -> tuple[bool, str]:
    """Apply one action, asking for privileges at most once for the whole list."""
    needs_auth = []
    problems = []
    managed = stack_units()
    for unit in units:
        if action not in DIRECT_VERBS or unit not in managed:
            needs_auth.append(unit)
            continue

        # The rules directory may be private, and a visible rule might be for
        # another user. Let systemd check the actual policy without prompting.
        r = subprocess.run(
            ["systemctl", "--no-ask-password", action, f"{unit}.service"],
            capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"},
        )
        if r.returncode == 0:
            continue
        # Never retry a real service failure (e.g. a bad Apache config) as root.
        detail = (r.stderr or r.stdout).strip() or f"{action} failed"
        if "Interactive authentication required" in detail or "Access denied" in detail:
            needs_auth.append(unit)
        else:
            problems.append(f"{unit}: {detail}")

    if needs_auth:
        try:
            ok, out, err = privileged.run(
                ["service", "--action", action, "--unit", *needs_auth]
            )
        except privileged.PrivilegeError as exc:
            problems.append(str(exc))
        else:
            if not ok:
                problems.append(err or out or f"systemctl {action} failed")

    if problems:
        return False, "\n".join(problems)
    return True, f"{', '.join(units)}: {action} ok"


def control(action: str, unit: str) -> tuple[bool, str]:
    """Control a single service; enable/disable always use the helper."""
    return _control_units(action, [unit])


def start_stack() -> tuple[bool, str]:
    """Start every installed stack unit that is not already running."""
    pending = [u for u in installed_stack_units() if not unit_active(u)]
    if not pending:
        return True, "All stack services already running"
    ok, msg = _control_units("start", pending)
    return ok, "Started: " + ", ".join(pending) if ok else msg


def stop_stack(confirmed: list[str] | None = None) -> tuple[bool, str]:
    """On quit, only stop services the user saw in the confirmation dialog."""
    pending = [u for u in installed_stack_units()
               if (confirmed is None or u in confirmed) and unit_active(u)]
    if not pending:
        return True, "No stack services were running"
    ok, msg = _control_units("stop", pending)
    return ok, "Stopped: " + ", ".join(pending) if ok else msg


# ---------------------------------------------------------------- preferences

def get_auto_start() -> bool:
    return bool(settings.load().get(_AUTO_START_KEY, True))


def set_auto_start(value: bool) -> None:
    settings.save({_AUTO_START_KEY: bool(value)})


def get_auto_stop() -> bool:
    return bool(settings.load().get(_AUTO_STOP_KEY, True))


def set_auto_stop(value: bool) -> None:
    settings.save({_AUTO_STOP_KEY: bool(value)})
