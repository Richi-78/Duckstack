#!/usr/bin/env bash
# Build as a normal user. Only explicitly listed application files are shipped.
set -euo pipefail
umask 022
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ $EUID -eq 0 || $(uname -sm) != 'Linux x86_64' ]]; then
    echo 'Build as a normal user on x86_64 Linux.' >&2
    exit 1
fi

cache=$PWD/build/appimage
mkdir -p "$cache" dist
work=$(mktemp -d "$cache/work.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
appdir=$work/DuckStack.AppDir
image=DuckStack-x86_64.AppImage

# Verify cached downloads too. A changed upstream continuous release must be
# reviewed and pinned again, never silently used to build a distributable.
fetch() {
    local name=$1 url=$2 sha=$3
    local dir=$cache
    if [[ ! -f $cache/$name ]]; then
        dir=$work
        curl --fail --show-error --location --retry 3 --proto '=https' \
            --output "$dir/$name" "$url"
    fi
    (cd "$dir" && printf '%s  %s\n' "$sha" "$name" | sha256sum -c -)
    if [[ $dir == "$work" ]]; then
        mv "$work/$name" "$cache/$name"
    fi
}

python=cpython-3.14.11+20261215-x86_64-unknown-linux-gnu-pgo+lto-full.tar.zst
fetch "$python" \
    "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/${python//+/%2B}" \
    10dca0b1914c61388687fa58b5df47b9aed7ced8aa0738c19775577d65a8ea74
fetch appimagetool-x86_64.AppImage \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage \
    e8c1169c4af66c3184d7ee110713d4be04befe671fa358e2c1591ee840553b03
fetch runtime-x86_64 \
    https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64 \
    617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46

# The standalone interpreter links libpython statically. Keep the standard
# library, Tcl/Tk, their native dependencies and the upstream license notices.
tar --zstd -xf "$cache/$python" -C "$work" \
    --exclude='*/site-packages' --exclude='*/ensurepip' --exclude='*/idlelib' \
    --exclude='*/config-3.*' --exclude='*/__pycache__' --exclude='*/test' \
    python/licenses python/install/bin/python3.14 python/install/lib/python3.14 \
    python/install/lib/tcl9.0 python/install/lib/tk9.0 python/install/lib/tcl9 \
    python/install/lib/libtcl9.0.so python/install/lib/libtcl9tk9.0.so \
    python/install/lib/libncursesw.so.6
mkdir "$appdir"
mv "$work/python/install" "$appdir/usr"
usr=$appdir/usr
ln -s python3.14 "$usr/bin/python3"
strip --strip-unneeded "$usr/bin/python3.14" "$usr"/lib/*.so* "$usr"/lib/python3.14/lib-dynload/*.so
app=$usr/share/duckstack
mkdir -p "$app/src" "$usr/share/licenses" "$usr/share/applications"
mv "$work/python/licenses" "$usr/share/licenses/python-build-standalone"
# Do not copy the checkout, home directory, settings or local project files.
install -m 644 main.py README.md "$app/"
install -m 644 src/{__init__,db_manager,detector,helper,icon,installer,platform_info}.py \
    src/{privileged,project_manager,services,settings,theme,ui,vhost_manager}.py "$app/src/"
install -m 755 packaging/appimage/AppRun "$appdir/AppRun"
ln -s ../../AppRun "$usr/bin/duckstack"
id=io.github.richi_78.duckstack
install -Dm 644 packaging/appimage/duckstack.appdata.xml "$usr/share/metainfo/$id.appdata.xml"
install -m 644 packaging/appimage/duckstack.desktop "$usr/share/applications/$id.desktop"
ln -s "usr/share/applications/$id.desktop" "$appdir/$id.desktop"
"$usr/bin/python3" -IBS tools/make_icon.py --out-dir "$usr/share/icons/hicolor" --sizes 256
ln -s usr/share/icons/hicolor/256x256/apps/duckstack.png "$appdir/duckstack.png"
ln -s duckstack.png "$appdir/.DirIcon"

# Keep runtime extraction caches inside the disposable work directory.
# Neither packaging nor the smoke test requires FUSE, a desktop or root.
export TMPDIR="$work"
tool=$cache/appimagetool-x86_64.AppImage
chmod +x "$tool"
ARCH=x86_64 "$tool" --appimage-extract-and-run --runtime-file "$cache/runtime-x86_64" \
    "$appdir" "$work/$image"
# Check the actual artifact, not just the input directory, before publishing it.
(cd "$work" && "./$image" --appimage-extract >/dev/null)
private=$(find "$work/squashfs-root" \( -iname projects.json -o -iname settings.json \
    -o -name '.env*' -o -iname '*.sqlite' -o -iname '*.sqlite3' -o -iname '*.db' \
    -o -iname '*.sql' -o -iname '*.php' -o -name '.git' -o -name '.ssh' \) -print -quit)
if [[ -n $private ]]; then
    echo "Refusing to ship a possible private file: $private" >&2
    exit 1
fi
echo 'Privacy check: no project registry, settings, site or database files found.'
"$work/$image" --appimage-extract-and-run --self-test
mv "$work/$image" "dist/$image"
(cd dist && sha256sum "$image" > "$image.sha256")
echo "Built dist/$image and dist/$image.sha256"
