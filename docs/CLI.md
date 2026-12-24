# Scaffold CLI contract

Barometer's first binary is deliberately small. It accepts at most one option. Matching is exact and case-sensitive, and success writes to standard output.

| Invocation | Output | Status |
| --- | --- | --- |
| `barometer`, `barometer --help`, `barometer -h` | Usage and current scope | 0 |
| `barometer --version` | `barometer 0.1.0-dev (Blood 0.0.21)` | 0 |
| Any other arguments, including extra operands | Fixed diagnostic on standard error | 2 |

The CLI does not echo invalid input. It has argument and console capabilities only. There are no network, file, time, or process capabilities in its package, and the tests run the built executable outside the checkout with an empty home. There is no configuration file, monitoring daemon, dashboard or installation service in this scaffold.
