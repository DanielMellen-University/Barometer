#!/bin/sh
set -eu

project=$(sed -n 's/^    name: "\([^"]*\)"$/\1/p' package.blood)
release=$(sed -n 's/^    version: "\([^"]*\)"$/\1/p' package.blood)
compiler=$(sed -n 's/^    toolchain: "\([^"]*\)"$/\1/p' package.blood)
test -n "$project"
test -n "$release"
test -n "$compiler"
test "$("$1" --version)" = "$project $release (Blood $compiler)"
printf '%s\n' 'native version agrees with the package manifest: passed'
