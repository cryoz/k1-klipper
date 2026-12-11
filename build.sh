#!/bin/sh
# Build the migrated K1 firmware profiles (optionally select profiles).
set -eu
exec "$(dirname "$0")/scripts/build-k1.sh" "$@"
