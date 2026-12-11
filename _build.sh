#!/bin/sh
# Compatibility entry point for building one firmware profile.
set -eu
if [ "$#" -ne 1 ]; then
    echo "Usage: $0 mcu|noz|bed|micro4" >&2
    exit 2
fi
exec "$(dirname "$0")/scripts/build-k1.sh" "$1"
