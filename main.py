#!/usr/bin/env python3
"""
DuckStack - Local Web Development Environment Manager for Linux
===============================================================

A XAMPP-like tool for Linux that simplifies setting up Apache + PHP + MySQL.

Usage:
    ./duckstack              # run as your normal user -- never with sudo
    ./duckstack --self-test  # check imports without opening the GUI or starting services

DuckStack requests administrator rights per-action through polkit (pkexec),
so only src/helper.py ever runs as root. Running the whole GUI as root causes
real damage: root-owned files appear in your projects and settings land in
/root instead of your home directory.
"""

import os
import shutil
import sys

# Ensure the project directory is in the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def refuse_root():
    """Refuse to run the GUI as root."""
    if os.geteuid() != 0:
        return
    print("Error: DuckStack must not be run as root.\n")
    print("Running the GUI as root writes root-owned files into your projects")
    print("and stores your project list in /root instead of your home directory.\n")
    print("Start it as your normal user:")
    print("    ./duckstack\n")
    print("You'll be prompted for a password only when DuckStack needs to")
    print("change Apache config, /etc/hosts, SELinux labels, or services.")
    sys.exit(1)


def check_prerequisites() -> bool:
    """Check if tkinter is available."""
    try:
        import tkinter  # noqa: F401
        return True
    except ImportError:
        return False


def main():
    """Main entry point."""
    refuse_root()

    if not check_prerequisites():
        print("Error: tkinter is not installed.")
        print("Install tkinter using your distribution's package manager (e.g. pacman -S tk).")
        sys.exit(1)

    import tkinter as tk
    from src import __version__, privileged
    from src.platform_info import apache_service, distro_family, package_manager, stack_units
    from src.ui import DuckStackApp

    if sys.argv[1:] == ["--self-test"]:
        # Importing the helper and parsing arguments have no system side effects.
        from src import helper
        helper.build_parser().parse_args(["service", "--action", "start", "--unit", apache_service()])
        tcl = tk.Tcl().eval("info patchlevel")
        print(f"DuckStack {__version__} runtime OK: Python {sys.version.split()[0]}, Tcl {tcl}, Tk {tk.TkVersion}")
        print(f"Host profile: {distro_family() or 'unsupported'}")
        if distro_family():
            print(f"Stack units: {', '.join(stack_units())}")
        return

    # A portable GUI does not make Fedora's paths safe to use on other hosts.
    # Check before constructing the app, which schedules automatic startup.
    if not (distro_family() and shutil.which("systemctl") and os.path.isdir("/run/systemd/system")):
        from tkinter import messagebox
        messagebox.showerror(
            "Unsupported Linux configuration",
            "DuckStack needs Debian, Ubuntu, Fedora or Arch Linux with systemd. "
            "No services or configuration files have been changed.",
        )
        sys.exit(1)

    manager = package_manager()
    if not shutil.which(manager):
        print(f"Warning: {manager} not found; package installation may not work.")

    can_escalate, mechanism = privileged.available()
    if not can_escalate:
        print(f"Warning: {mechanism}.")
        print("Virtual hosts and service control will not work.")
        install = {"pacman": "pacman -S polkit", "dnf": "dnf install polkit",
                   "apt-get": "apt-get install policykit-1"}[manager]
        print(f"Install polkit with your package manager (e.g. sudo {install}).")
    else:
        print(f"Privileged actions will use: {mechanism}")

    root = tk.Tk()
    app = DuckStackApp(root)

    # Center the window
    root.update_idletasks()
    width = root.winfo_width()
    height = root.winfo_height()
    x = (root.winfo_screenwidth() // 2) - (width // 2)
    y = (root.winfo_screenheight() // 2) - (height // 2)
    root.geometry(f'+{x}+{y}')

    root.mainloop()


if __name__ == "__main__":
    main()
