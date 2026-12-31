# Barometer

Barometer is a Linux network timing tool written in [Blood](https://blood-lang.org/). It runs bounded, explicitly selected TCP, UDP echo, system DNS, unprivileged ICMP measurements with explicit TCP fallback, and explicit local Wi-Fi status, and explicit history storage in a selected app-owned data folder, and a config file it can print back, and a background agent with a systemd user service that records scheduled rounds. The read-only dashboard serves stored measurements on IPv4 loopback.

## Build and test

From the repository root on Linux, with Clang 16+, `lld`, `curl`, `sha256sum`, Python 3, and standard shell tools available:

```sh
sh scripts/install-blood-linux.sh "$PWD/build/toolchain"
export PATH="$PWD/build/toolchain/toolchains/v0.0.21:$PATH"
sh scripts/verify.sh
./build/barometer --help
./build/barometer --version
./build/barometer probe dns localhost 1000
./build/barometer config
./build/barometer agent --once
```

The installer downloads the pinned Blood 0.0.21 release. The build and test command runs without external targets, checks the package, compiles `build/barometer`, and exercises the native binary with local fixtures only. Tested on Linux x86-64-v3; the bootstrap also selects the upstream arm64 archive on aarch64, which this CI does not cover.

See the [CLI contract](docs/CLI.md) for output and limits, the [configuration guide](docs/CONFIG.md) for settings and defaults, the [history format](docs/history-format.md) for stored samples, the [agent guide](docs/AGENT.md), the [service guide](docs/SERVICE.md), and [the backlog](BACKLOG.md) for planned work. Run `./build/barometer dashboard` to open the [local dashboard](docs/DASHBOARD-MODEL.md).
