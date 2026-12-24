# Barometer

Barometer is the start of a network weather map for Linux, written in [Blood](https://blood-lang.org/). This scaffold builds a command-line program but does not probe hosts, collect data, or start a service.

## Build and test

From the repository root on Linux, with Clang 16+, `lld`, `curl`, `sha256sum`, and standard shell tools available:

```sh
sh scripts/install-blood-linux.sh "$PWD/build/toolchain"
export PATH="$PWD/build/toolchain/toolchains/v0.0.21:$PATH"
sh scripts/verify.sh
./build/barometer --help
./build/barometer --version
```

The installer downloads the pinned Blood 0.0.21 release. The build and test command runs offline, checks the package, compiles `build/barometer`, and exercises the native binary. Tested on Linux x86-64-v3; the bootstrap also selects the upstream arm64 archive on aarch64, which this CI does not cover.

See the [CLI contract](docs/CLI.md) for exact input and exit behavior, and [the backlog](BACKLOG.md) for planned work.
