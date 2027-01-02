#!/data/data/com.termux/files/usr/bin/bash
# Run from Termux. All setup is inside the function so a truncated download
# cannot start installation before the complete function has been received.
set -eu

install_selrotiux() {
    if [[ -z "${PREFIX:-}" || ! -d /system/bin ]] || ! command -v pkg >/dev/null; then
        echo 'Open Termux on Android and run this command there.' >&2
        exit 1
    fi

    local version=0.36.0
    local expected=dd690a776ed9516f7ce6ccbb11fe596660ea1d99fbe4495d5267115b337bbf7c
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
