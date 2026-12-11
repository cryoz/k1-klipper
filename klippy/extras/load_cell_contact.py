# Nozzle contact measurements without registering a printer probe.
# This file may be distributed under the terms of the GNU GPLv3 license.
from . import load_cell, load_cell_probe as lc, probe, trigger_analog
from . import hx71x, ads1220, cs1237, ads131m0x


class NozzleOffsets:
    def get_offsets(self, gcmd=None):
        return (0., 0., 0.)


class LoadCellContact:
    def __init__(self, config):
        # Upstream tap analysis imports NumPy in its primary-probe constructor.
        import numpy
        lc.np = numpy
        sensors = {}
        for choices in (hx71x.HX71X_SENSOR_TYPES, ads1220.ADS1220_SENSOR_TYPE,
                        cs1237.CS1237_SENSOR_TYPE, ads131m0x.ADS131M0X_SENSOR_TYPES):
            sensors.update(choices)
        sensor = config.getchoice('sensor_type', sensors)(config)
        self.load_cell = load_cell.LoadCell(config, sensor)
        config_helper = lc.LoadCellProbeConfigHelper(config, self.load_cell)
        trigger = trigger_analog.MCU_trigger_analog(sensor)
        queue = trigger.get_dispatch().get_command_queue()
        sos = trigger_analog.MCU_SosFilter(sensor.get_mcu(), queue, 4)
        trigger.setup_sos_filter(sos)
        filters = lc.ContinuousTareFilterHelper(config, sensor, sos)
        self.params = lc.LoadCellParameterHelper(config)
        move = lc.LoadCellProbingMove(config, self.load_cell, trigger,
                                     self.params, filters, config_helper)
        self.tap = lc.TappingMove(config, move, config_helper)
        session = lc.TapSession(config, self.tap, NozzleOffsets(), self.params)
        self.session = probe.SampleAveragingHelper(config, self.params,
            session.start_probe_session, nozzle_probe=True)

    def start_probe_session(self, gcmd):
        # Internal measurement interface; no global probe or probe commands.
        return self.session.start_probe_session(gcmd)

    def get_status(self, eventtime):
        status = self.load_cell.get_status(eventtime)
        status.update(self.tap.get_status(eventtime))
        return status


def load_config_prefix(config):
    return LoadCellContact(config)
