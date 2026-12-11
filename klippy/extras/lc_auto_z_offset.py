# Calibrate a primary probe against an independent nozzle-contact measurement.
# Based on the loadcell auto-offset workflow by Marc Hillesheim and CryoZ.
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
import math
from decimal import Decimal, ROUND_HALF_UP


class AutoZOffsetCalibration:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.gcode = self.printer.lookup_object('gcode')
        self.center = config.getfloatlist('center_xy_position', count=2)
        self.z_hop = config.getfloat('z_hop', 10., above=0.)
        self.z_hop_speed = config.getfloat('z_hop_speed', 15., above=0.)
        self.speed = config.getfloat('speed', 10., above=0.)
        self.adjust = config.getfloat('offsetadjust', 0.)
        self.minimum = config.getfloat('offset_min', -2.)
        self.maximum = config.getfloat('offset_max', 2., above=self.minimum)
        name = config.get('secondary_probe')
        self.contact_name = name if ' ' in name else 'load_cell_contact ' + name
        self.primary_section = 'bltouch' if config.has_section('bltouch') else 'probe'
        self.last_result = None
        self.gcode.register_command('LC_AUTO_Z_OFFSET', self.cmd_AUTO_Z_OFFSET,
                                   desc='Measure absolute primary-probe Z offset')

    def _sample(self, obj, gcmd):
        session = obj.start_probe_session(gcmd)
        try:
            session.run_probe(gcmd)
            result = session.pull_probed_results()[0]
        except BaseException:
            try:
                session.end_probe_session()
            except Exception:
                logging.exception('Auto Z session cleanup')
            raise
        session.end_probe_session()
        return result

    def _offset(self, value):
        command = self.gcode.create_gcode_command('SET_GCODE_OFFSET', '',
                                                 {'Z': str(value)})
        self.printer.lookup_object('gcode_move').cmd_SET_GCODE_OFFSET(command)

    def _lift(self, toolhead, maximum, gcmd):
        z = toolhead.get_position()[2]
        target = min(z + self.z_hop, maximum)
        if target <= z:
            raise gcmd.error('Auto Z: no room for Z retract')
        toolhead.manual_move([None, None, target], self.z_hop_speed)

    def cmd_AUTO_Z_OFFSET(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        eventtime = self.printer.get_reactor().monotonic()
        status = toolhead.get_status(eventtime)
        if not all(axis in status['homed_axes'] for axis in 'xyz'):
            raise gcmd.error('Auto Z: home X, Y and Z first')
        nomove = gcmd.get_int('NOMOVE', 0, minval=0, maxval=1)
        apply = gcmd.get_int('SET', 0, minval=0, maxval=1)
        save = gcmd.get_int('SAVE', 0, minval=0, maxval=1)
        if save:
            raise gcmd.error('Auto Z: SAVE=1 is disabled; enter the measured z_offset in the probe configuration manually')
        klicky = gcmd.get_int('KLICKY', 0, minval=0, maxval=1)
        adjustment = gcmd.get_float('OFFSETADJUST', self.adjust)
        primary = self.printer.lookup_object('probe')
        contact = self.printer.lookup_object(self.contact_name)
        offsets = primary.get_offsets()
        start = toolhead.get_position()
        point = ([start[i] + offsets[i] for i in range(2)]
                 if nomove else list(self.center))
        main_xy = [point[i] - offsets[i] for i in range(2)]
        for xy in (main_xy, point):
            for i in range(2):
                if not status['axis_minimum'][i] <= xy[i] <= status['axis_maximum'][i]:
                    raise gcmd.error('Auto Z: measurement point outside travel')
        maximum = status['axis_maximum'][2]
        lock = None
        if klicky:
            variables = self.printer.lookup_object('gcode_macro _KLICKY_VARIABLES')
            lock = variables.get_status(eventtime)['probe_attached_lock']
        self.last_result = None
        # Deliberately discard the previous babystepping before measuring.
        self._offset(0.)
        try:
            if klicky:
                self.gcode.run_script_from_command('SET_GCODE_VARIABLE MACRO=_KLICKY_VARIABLES VARIABLE=probe_attached_lock VALUE=1')
            self._lift(toolhead, maximum, gcmd)
            if klicky:
                self.gcode.run_script_from_command('ATTACH_PROBE')
            toolhead.manual_move(main_xy, self.speed)
            main = self._sample(primary, gcmd)
            self._lift(toolhead, maximum, gcmd)
            if klicky:
                self.gcode.run_script_from_command('SET_GCODE_VARIABLE MACRO=_KLICKY_VARIABLES VARIABLE=probe_attached_lock VALUE=0')
                self.gcode.run_script_from_command('DOCK_PROBE')
                # Refuse a nozzle measurement with a still-attached Klicky.
                variables = self.printer.lookup_object('gcode_macro _KLICKY_VARIABLES')
                if variables.get_status(eventtime)['probe_attached']:
                    raise gcmd.error('Auto Z: Klicky did not dock')
            toolhead.manual_move(point, self.speed)
            nozzle = self._sample(contact, gcmd)
            self._lift(toolhead, maximum, gcmd)
            if nomove:
                toolhead.manual_move(start[:2], self.speed)
            if any(abs(getattr(main, 'bed_' + axis) - getattr(nozzle, 'bed_' + axis)) > .01
                   for axis in ('x', 'y')):
                raise gcmd.error('Auto Z: measurements were not at the same bed point')
            value = main.test_z - nozzle.test_z + adjustment
            if not math.isfinite(value) or not self.minimum <= value <= self.maximum:
                raise gcmd.error('Auto Z: calculated offset outside configured limits')
            value = float(Decimal(str(value)).quantize(Decimal('.001'), rounding=ROUND_HALF_UP))
            gcmd.respond_info('Auto Z: Klicky test_z=%.6f, nozzle contact_z=%.6f, absolute offset=%.3f' % (main.test_z, nozzle.test_z, value))
            gcmd.respond_info('Enter [%s] z_offset: %.3f in the probe configuration manually; no calibration was saved' % (self.primary_section, value))
            if apply:
                self._offset(offsets[2] - value)
            self.last_result = {'offset': value, 'main_test_z': main.test_z,
                                'nozzle_contact_z': nozzle.test_z}
        finally:
            # Restore only the macro lock; do not move after a failed probe.
            if lock is not None and not self.printer.is_shutdown():
                self.gcode.run_script_from_command('SET_GCODE_VARIABLE MACRO=_KLICKY_VARIABLES VARIABLE=probe_attached_lock VALUE=%s' % lock)

    def get_status(self, eventtime):
        return {'last_result': self.last_result}


def load_config(config):
    return AutoZOffsetCalibration(config)
