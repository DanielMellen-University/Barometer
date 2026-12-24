# Wi-Fi reading

The Wi-Fi parser reads Linux wireless statistics as data, not as a command.
It extracts the wireless interface label, link quality and any unambiguous
negative dBm level from a `/proc/net/wireless`-shaped input. Quality is the
driver's raw number, not a percentage. A relative or invalid signal reading
is not labelled dBm. Without a selected name, the first valid row wins;
there is no attempt to compare signal figures across different drivers.

A header-only input means wired or no Wi-Fi. Invalid measurements are a
separate unavailable state. If a named interface is requested, an absent
or invalid name is reported unavailable instead of falling back to a
different radio.

The optional `iw dev IFACE link` adapter can supplement signal, transmit
bitrate and frequency. It is confined to the fixed system executable names
`/usr/sbin/iw` and `/usr/bin/iw`, uses a single validated literal interface
argument, has a 500 ms subprocess deadline and does not use a shell or PATH.
Missing, failing, timed-out, disconnected, ambiguous or oversized optional
output does not replace available kernel measurements. The metric report
doesn't include an SSID, station address, connection counters or raw output.

The explicit `barometer wifi [IFACE]` command is the only live entry point.
It reads the fixed `/proc/net/wireless` path and, for a found interface,
checks only the two fixed `iw` paths above before running one bounded
supplemental command. It writes nothing and stores no history. The package
manifest already carried the filesystem and process capabilities from the
ping work; this command adds no new capability and uses them only for the
fixed read-only wireless status paths named here.

The tests use only committed synthetic input fixtures and fake subprocess
results; they do not read the host wireless table or run a host `iw`.
Actual Wi-Fi hardware and operating-system deployments have not been
verified.
