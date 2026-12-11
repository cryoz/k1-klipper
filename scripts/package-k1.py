#!/usr/bin/env python3
"""Build and package a pinned K1 revision for later manual hardware acceptance."""
import argparse
import binascii
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--config-dir', type=Path)
    args = parser.parse_args()
    if git('status', '--porcelain'):
        parser.error('Commit or preserve working changes before packaging')
    output = args.output.resolve()
    if output.exists():
        parser.error('Output directory already exists; choose a new directory')
    for test in ('test_auto_z.py', 'test_auto_z_save_config.py', 'test_host_migration.py'):
        subprocess.run([sys.executable, str(ROOT/'test/k1'/test)], cwd=ROOT, check=True)
    subprocess.run([str(ROOT/'build.sh')], cwd=ROOT, check=True)
    revision = git('rev-parse', 'HEAD')
    output.mkdir(parents=True)
    manifest = {'commit': revision, 'hardware_verified': False,
                'linux_mcu': 'Build separately on OrangePi; not included',
                'files': {}, 'firmware': {}}
    for profile in ('mcu', 'noz', 'bed', 'micro4'):
        source = ROOT/'out'/('k1-'+profile)
        dictionary = json.loads((source/'klipper.dict').read_text())
        if 'dirty' in dictionary['version']:
            raise RuntimeError('Dirty firmware build: '+profile)
        data = bytearray((source/'klipper.bin').read_bytes())
        if profile != 'micro4':
            crc, size = struct.unpack_from('<HI', data, 0x20c)
            data[0x20c:0x212] = b'\0'*6
            if crc != binascii.crc_hqx(data, 0) or size != len(data) or size % 4:
                raise RuntimeError('Invalid Creality image: '+profile)
        destination = output/'firmware'/profile
        destination.mkdir(parents=True)
        for name in ('klipper.bin', 'klipper.elf', 'klipper.dict', 'defconfig'):
            shutil.copy2(source/name, destination/name)
        shutil.copy2(ROOT/'out'/('k1-'+profile+'.config'), destination/'build.config')
        manifest['firmware'][profile] = {'bytes': len(data), 'version': dictionary['version']}
    subprocess.run(['git', 'archive', '--format=tar.gz', '--prefix=k1-klipper/',
                    '-o', str(output/'klipper-source.tar.gz'), revision], cwd=ROOT, check=True)
    if args.config_dir:
        directory = args.config_dir.resolve()
        # Only the explicitly staged printer configuration, not service credentials/databases.
        names = ('printer.cfg', 'klicky.cfg', 'sensorless.cfg', 'gcode_macro.cfg',
                 'start_macro.cfg', 'useful-macros.cfg', 'klipper_cmd.cfg',
                 'spoolman.cfg', 'shaketune.cfg', 'loadcell-contact.cfg')
        destination = output/'printer-config'
        destination.mkdir()
        for name in names:
            shutil.copy2(directory/name, destination/name)
    if git('rev-parse', 'HEAD') != revision or git('status', '--porcelain'):
        raise RuntimeError('Source revision changed during packaging')
    for path in sorted(output.rglob('*')):
        if path.is_file():
            manifest['files'][str(path.relative_to(output))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print('Prepared for manual acceptance:', output)

if __name__ == '__main__':
    main()
