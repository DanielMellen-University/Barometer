#!/bin/sh
# Install a verified upstream toolchain in a caller-owned directory, not in PATH.
set -eu

if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    printf '%s\n' 'usage: sh scripts/install-blood-linux.sh INSTALL-DIRECTORY' >&2
    exit 2
fi

version=0.0.21
revision=37743b769c9addf5c6ed0357caede6d6e8979992
case "$(uname -sm)" in
    'Linux x86_64')
        host=linux-x86_64
        archive_hash=d04da5052614a835d88a8b8f8e6a49d1a0351bdb8d20b0428f71d397247ab53c
        ;;
    'Linux aarch64')
        host=linux-arm64
        archive_hash=6b64e1616218c160e4d42788cf559bff881f454b457e60e7df96f60ffa298870
        ;;
    *)
        printf '%s\n' 'Barometer requires Linux x86_64 or aarch64.' >&2
        exit 2 ;;
esac

tmp=$(mktemp -d "${TMPDIR:-/tmp}/barometer-toolchain.XXXXXX")
trap 'rm -rf -- "$tmp"' 0
trap 'exit 1' HUP INT TERM

archive="blood-$version-$host.tar.gz"
base_url="https://github.com/anomalyco/blood/releases/download/v$version"
fetch() {
    curl -q --proto '=https' --proto-redir '=https' --tlsv1.2         --max-redirs 5 --connect-timeout 15 --max-time 240 --retry 2         -fsSL -o "$tmp/$1" -- "$2"
}
fetch install.sh "https://raw.githubusercontent.com/anomalyco/blood/$revision/tools/install/install.sh"
fetch SHA256SUMS.txt "$base_url/SHA256SUMS.txt"
fetch "$archive" "$base_url/$archive"
(
    cd "$tmp"
    printf '%s  %s\n' \
        56f2d69efbca86a911f67daf073b426152a68a7cae29757f5aa83f20b8008a10 install.sh \
        a4171763d617b10ab8adf0ba11562330093665c62884bbc460217a55904073b5 SHA256SUMS.txt \
        "$archive_hash" "$archive" | sha256sum -c -
)
sh "$tmp/install.sh" --version "$version" --repo anomalyco/blood \
    --root "$1" --archive "$tmp/$archive" --checksums "$tmp/SHA256SUMS.txt" --no-default
