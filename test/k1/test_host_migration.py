#!/usr/bin/env python3
"""Exercise real migrated host methods with fake MCU/G-Code objects only."""
import ast
import logging
import math
from pathlib import Path
import types

ROOT = Path(__file__).resolve().parents[2]

def real_class(filename, classname):
    p = ROOT / 'klippy/extras' / filename
    tree = ast.parse(p.read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == classname)
    env = {'logging': logging, 'math': math, 'REPORT_TIME': .3,
           'SAMPLE_TIME': .001, 'SAMPLE_COUNT': 8, 'RANGE_CHECK_COUNT': 4}
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(p), 'exec'), env)
    return env[classname]

Temperature = real_class('temperature_mcu.py', 'PrinterTemperatureMCU')
for mcu_name, slope in [('gd32e230', 3.3/-.0043), ('gd32e230x8', 3.3/-.0043),
                        ('gd32f303', 3.3/-.0041), ('gd32f303xb', 3.3/-.0041),
                        ('gd32f303xe', 3.3/-.0041)]:
    sensor = Temperature.__new__(Temperature)
    fake_mcu = types.SimpleNamespace(lookup_query_command=lambda *a: None,
             get_constants=lambda: {'MCU': mcu_name}, get_name=lambda: mcu_name)
    adc_calls = []
    sensor.mcu_adc = types.SimpleNamespace(get_mcu=lambda: fake_mcu,
        setup_adc_sample=lambda *a, **k: adc_calls.append((a, k)))
    sensor.diag_helper = types.SimpleNamespace(setup_diag_minmax=lambda *a: None)
    sensor.temp1 = sensor.temp2 = None
    sensor.min_temp, sensor.max_temp = -50., 150.
    sensor.handle_mcu_identify()
    assert math.isclose(sensor.slope, slope)
    assert math.isclose(sensor.calc_temp(1.45/3.3), 25.)
    assert adc_calls[0][0] == (.3, .001, 8)
    callbacks = []
    sensor.setup_callback(lambda t, v: callbacks.append((t, v)))
    sensor.adc_callback([(10., 0.), (11., 1.45/3.3)])
    assert math.isclose(callbacks[0][0], 11.008)
    assert math.isclose(callbacks[0][1], 25.)

Thermal = real_class('z_thermal_adjust.py', 'ZThermalAdjuster')
registered = []
thermal = Thermal.__new__(Thermal)
thermal.gcode = types.SimpleNamespace(register_mux_command=lambda *a, **k: registered.append(a))
thermal.register_commands('nozzle')
assert registered[0][:3] == ('SET_Z_THERMAL_ADJUST', 'COMPONENT', 'nozzle')
thermal.register_commands(None)
assert registered[1][:3] == ('SET_Z_THERMAL_ADJUST', 'COMPONENT', None)
print('GD32 aliases, preserved calibration, ADC callback/sample API, thermal mux: passed')
