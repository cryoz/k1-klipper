#!/usr/bin/env python3
"""Exercise native SAVE_CONFIG on temporary files, without MCU or restart."""
import configparser
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('test_native_config',ROOT/'klippy/configfile.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
for included_z in (False,True):
    with tempfile.TemporaryDirectory(prefix='auto-z-save-') as tmp:
        folder=Path(tmp);root=folder/'printer.cfg';included=folder/'klicky.cfg'
        included.write_text('[probe]\nx_offset: -33\n'+('z_offset: 3.58\n' if included_z else ''))
        root.write_text('[include klicky.cfg]\n'+('' if included_z else '[probe]\nz_offset: 3.58\n'))
        before=root.read_bytes();restarts=[]
        auto=m.ConfigAutoSave.__new__(m.ConfigAutoSave)
        auto.fileconfig=configparser.RawConfigParser()
        auto.fileconfig.add_section('probe');auto.fileconfig.set('probe','z_offset','3.600')
        auto.printer=NS(get_start_args=lambda:{'config_file':str(root)},
            command_error=RuntimeError,
            lookup_object=lambda name:NS(request_restart=lambda why:restarts.append(why)))
        command=NS(error=RuntimeError)
        try:auto.cmd_SAVE_CONFIG(command)
        except RuntimeError as error:
            assert included_z and 'conflicts with included value' in str(error)
            assert root.read_bytes()==before and not restarts
        else:
            assert not included_z and restarts==['restart']
            regular,saved=auto._find_autosave_data(root.read_text())
            cfg=m.ConfigFileReader().build_fileconfig(saved,'autosave')
            assert cfg.get('probe','z_offset')=='3.600'
            assert included.read_text()=='[probe]\nx_offset: -33\n'
print('Native SAVE_CONFIG: root persistence passes; included-value conflict retained')
