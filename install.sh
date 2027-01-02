#!/data/data/com.termux/files/usr/bin/bash
# Run from Termux. All setup is inside the function so a truncated download
# cannot start installation before the complete function has been received.
set -eu

install_selrotiux() {
    if [[ -z "${PREFIX:-}" || ! -d /system/bin ]] || ! command -v pkg >/dev/null; then
        echo 'Open Termux on Android and run this command there.' >&2
        exit 1
    fi

    local version=0.34.0
    local expected=43fa9accb37e4f05a6fadd050a03ebc0caf4785bb2cf7eaae1f6f1c89d3d3247
    local name="selrotiux-$version-install.sh"
    local url="https://github.com/dont-commit/selrotiUX-by-neupane/releases/download/v$version/$name"

    umask 077
    work=$(mktemp -d)
    trap 'rm -f -- "$work/setup.sh"; rmdir -- "$work"' EXIT

    echo "Downloading selrotiUX $version from GitHub…"
    curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location --retry 2 --output "$work/setup.sh" "$url"
    if ! (cd "$work" && printf '%s  setup.sh\n' "$expected" | sha256sum -c -); then
        echo 'The installer did not match the release. Installation stopped.' >&2
        exit 1
    fi

    local -a missing=()
    local package
    for package in python python-pip termux-am util-linux openssl-tool; do
        if [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true) != 'install ok installed' ]]; then
            missing+=("$package")
        fi
    done
    if (( ${#missing[@]} )); then
        echo "Installing missing Termux packages: ${missing[*]}"
        pkg install -y "${missing[@]}" </dev/tty
    fi

    bash "$work/setup.sh" "$@"
}

install_selrotiux "$@"
