#!/bin/sh
# Build the K1 migration firmware set without accessing printer devices.
set -eu
cd "$(dirname "$0")/.."
if [ "$#" -eq 0 ]; then
    set -- mcu noz bed micro4
fi
for profile in "$@"; do
    case "$profile" in
        mcu|noz|bed|micro4) ;;
        *) echo "Unknown profile: $profile (expected mcu, noz, bed or micro4)" >&2; exit 2 ;;
    esac
done
for profile in "$@"; do
    build_dir="out/k1-$profile"
    build_config="out/k1-$profile.config"
    mkdir -p "$build_dir"
    case "$profile" in
        micro4) preset="src/configs/K1_micro4_defconfig" ;;
        *) preset="src/configs/K1_${profile}_stm32_defconfig" ;;
    esac
    cp "$preset" "$build_config"
    make "OUT=$build_dir/" "KCONFIG_CONFIG=$PWD/$build_config" olddefconfig
    # Refresh the dictionary/build version even when only Git HEAD changed.
    rm -f "$build_dir/compile_time_request.o"
    make -j"${JOBS:-2}" "OUT=$build_dir/" "KCONFIG_CONFIG=$PWD/$build_config"
    mkdir -p outfw
    cp "$build_dir/klipper.bin" "outfw/${profile}_klipper.bin"
done
