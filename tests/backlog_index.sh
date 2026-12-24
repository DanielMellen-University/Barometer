#!/bin/sh
set -eu

# The scaffold backlog mirrors the assigned IDs exactly, without calling AgentBoard.
actual=$(sed -n 's/^- \*\*\(BM-[0-9][0-9][0-9]\)\*\*: .*/\1/p' BACKLOG.md)
expected=$(awk 'BEGIN { for (i = 1; i <= 14; i++) printf "BM-%03d\n", i }')
if [ "$actual" != "$expected" ]; then
    printf '%s\n' 'Backlog must contain the ordered, unique BM-001 through BM-014 IDs.' >&2
    exit 1
fi
printf '%s\n' 'Barometer backlog contains the 14 assigned ticket IDs: passed'
