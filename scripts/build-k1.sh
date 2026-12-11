#!/bin/sh
# Build the K1 migration firmware set without accessing printer devices.
set -eu
cd "$(dirname "$0")/.."
for profile in mcu noz bed micro4; do
    build_dir="out/k1-$profile"
    build_config="out/k1-$profile.config"
    mkdir -p "$build_dir"
    case "$profile" in
        micro4) preset="src/configs/K1_micro4_defconfig" ;;
        *) preset="src/configs/K1_${profile}_stm32_defconfig" ;;
    esac
    cp "$preset" "$build_config"
    make "OUT=$build_dir/" "KCONFIG_CONFIG=$PWD/$build_config" olddefconfig
    make -j"${JOBS:-2}" "OUT=$build_dir/" "KCONFIG_CONFIG=$PWD/$build_config"
done
