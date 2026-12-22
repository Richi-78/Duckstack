# 🦆 DuckStack

**A simple local PHP development stack for Linux.** DuckStack brings Apache,
PHP-FPM, MySQL/MariaDB and SQLite together in one friendly desktop app, making
it easier to run small PHP sites and projects locally.

## Why DuckStack?

Not every useful web project needs a JavaScript toolchain or containers. Many
personal sites, existing PHP applications and small prototypes still use PHP,
Apache and a straightforward SQL database. DuckStack aims to make that classic
local-development workflow approachable: manage projects, local domains, web
services and databases from one place, using the packages your distribution
already provides.

## Features

- Detect and install the native PHP, Apache, database and SQLite packages.
- Register projects and create Apache virtual hosts with local `.local` names.
- Use SQLite per project or create MySQL/MariaDB databases and users.
- Start, stop and inspect PHP-FPM, Apache and MySQL/MariaDB together or individually.
- Optionally start the stack with DuckStack and choose whether to stop it on exit.
- Request administrator access through polkit only for the specific operations
  that need it; the GUI itself never runs as root.
- Build a portable x86_64 AppImage with Python and Tcl/Tk included.

## Download and run

Download **[`DuckStack-x86_64.AppImage`](dist/DuckStack-x86_64.AppImage)** and its
[SHA-256 checksum](dist/DuckStack-x86_64.AppImage.sha256). Then run:

```bash
sha256sum -c DuckStack-x86_64.AppImage.sha256
chmod +x DuckStack-x86_64.AppImage
./DuckStack-x86_64.AppImage
```

If FUSE is unavailable:

```bash
./DuckStack-x86_64.AppImage --appimage-extract-and-run
```

The AppImage bundles the **DuckStack application runtime**, not Apache, PHP or a
database. Those services are installed and managed as native host packages; this
is not a container or a complete bundled server. The first run creates a fresh
profile at `~/.local/share/duckstack/`.

## Supported systems

A graphical Linux desktop with systemd, polkit and a polkit authentication
agent is required. Package installation uses the host's package manager.

| Distribution | Package manager | Apache | PHP-FPM | Database service |
|---|---|---|---|---|
| Debian / Ubuntu | APT | `apache2` | Detects installed `phpX.Y-fpm` | Existing MySQL, otherwise MariaDB |
| Fedora | DNF | `httpd` | `php-fpm` | `mysqld` |
| Arch / CachyOS | pacman | `httpd` | `php-fpm` | `mariadb` |

Debian and Ubuntu use version-specific PHP packages and sockets. DuckStack
configures Apache's `sites-available` and `sites-enabled` directories and
validates virtual hosts with `apache2ctl configtest`. On Arch and CachyOS, the
MariaDB data directory may need its one-time initialisation before the service
can start:

```bash
sudo mariadb-install-db --user=mysql --basedir=/usr --datadir=/var/lib/mysql
```

Fedora/Arch-family SELinux and Apache conventions are also supported. Other
distributions, display servers and CPU architectures have not been verified.

## Build from source

Python 3.10+ and Tk are needed to run from source. For example:

```bash
# Debian / Ubuntu
sudo apt install python3 python3-tk pkexec acl

# Fedora
sudo dnf install python3 python3-tkinter polkit

# Arch / CachyOS
sudo pacman -S python tk polkit

./duckstack
```

Always run DuckStack as your **normal user**, never with `sudo`. Package
installation, configuration and AppImage building require no root shell. To
install the source version into your desktop application menu, run
`./install.sh`; remove that launcher with `./install.sh --uninstall`.

### Build the AppImage

On x86_64 Linux with Bash, `curl`, `zstd`, `binutils` and `desktop-file-utils`:

```bash
./tools/build_appimage.sh
./dist/DuckStack-x86_64.AppImage --self-test
```

The build script verifies SHA-256-pinned Python and AppImage tools, caches the
downloads in `build/appimage/` and scans the finished image for accidentally
included project or settings files. The GitHub Actions workflow builds and
uploads an AppImage artifact on manual runs and `v*` tags; it does not publish
a GitHub Release automatically. The AppImage and checksum are committed here
for convenience; use **Releases** for future downloadable versions.

## Data and privacy

DuckStack uses only `~/.local/share/duckstack/` (or `$HOME` plus that path). It
does not scan, import or migrate a LocalStack profile. To transfer an existing
project registry, manually copy `projects.json` into the DuckStack folder;
review it first, since it can contain database passwords. Project files stay in
their existing folders. Neither personal projects nor user preferences are part
of the AppImage.

The window runs unprivileged. A narrowly scoped polkit helper performs only the
system operations DuckStack needs. Starting or stopping several services
requests authentication at most once. You can optionally install an
administrator-approved polkit rule for passwordless control of the exact stack
units; this rule also applies to those units outside DuckStack. DuckStack never
stores an administrator password.

## License

MIT. See [`LICENSE`](LICENSE).
