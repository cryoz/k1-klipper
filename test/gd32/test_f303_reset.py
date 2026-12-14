#!/usr/bin/env python3
"""Exercise reset logging with Klipper's protocol codec and a fake UART."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'klippy'))
import mcu, msgproto

CMD = 'gd32_get_reset_status'
RESP = 'gd32_reset_status status=%u'


class ResetTest(unittest.TestCase):
    def setup_connection(self, dictionary, fileoutput=False):
        parser = msgproto.MessageParser()
        parser.process_identify(dictionary, decompress=False)
        self.serial = Mock()
        self.serial.get_msgparser.return_value = parser
        self.serial.raw_send_wait_ack.side_effect = self.reply
        self.printer = Mock(command_error=RuntimeError)
        self.printer.get_start_args.return_value = (
            {'debugoutput': 'test'} if fileoutput else {})
        chip = mcu.MCU.__new__(mcu.MCU)
        conn = self.conn = mcu.MCUConnectHelper.__new__(mcu.MCUConnectHelper)
        chip._conn_helper, conn._mcu = conn, chip
        chip._printer = conn._printer = self.printer
        chip._serial = conn._serial = self.serial
        conn._name = 'nozzle_mcu'
        conn._reset_info = None
        conn._attach = conn._attach_file = Mock()

    def reply(self, data, *args):
        parser = self.serial.get_msgparser()
        self.assertEqual(data, parser.lookup_command(CMD).encode([]))
        callback, name, oid = self.serial.register_response.call_args[0]
        self.assertEqual(name, 'gd32_reset_status')
        fmt = parser.lookup_command(RESP)
        params, _ = fmt.parse(fmt.encode([self.status]), 0)
        callback(params)

    def setUp(self):
        self.dictionary = json.dumps({
            'commands': {'emergency_stop': 3, CMD: 4}, 'responses': {RESP: 5}})
        self.setup_connection(self.dictionary)

    def test_flags(self):
        for status, flags in [(0, 'UNKNOWN'), (3, 'UNKNOWN'),
                              (0x20000003, 'FWDGT'), (0x10000000, 'SOFTWARE'),
                              (0xcc000000, 'EXTERNAL|POWER|WWDGT|LOW_POWER')]:
            self.status = status
            self.conn._mcu_identify()
            expected = ("MCU 'nozzle_mcu' GD32 boot RCU_RSTSCK=0x%08x"
                        " reset_flags=%s" % (status, flags))
            self.assertIn(expected, self.conn.log_info())
            self.assertEqual(self.conn.log_info().count(expected), 1)
        self.assertEqual(self.serial.raw_send_wait_ack.call_count, 5)

    def test_skip(self):
        for data, debug in [(self.dictionary, True), (json.dumps({
                'commands': {'emergency_stop': 3}, 'responses': {}}), False)]:
            self.setup_connection(data, debug)
            self.conn._mcu_identify()
            self.serial.raw_send_wait_ack.assert_not_called()
            self.assertNotIn('reset_flags', self.conn.log_info())

    def test_missing_reply(self):
        self.serial.raw_send_wait_ack.side_effect = None
        with self.assertLogs(level='WARNING') as logs:
            self.conn._mcu_identify()
        self.assertIn('GD32 reset query failed', logs.output[0])
        self.assertIsNotNone(self.conn._emergency_stop_cmd)


if __name__ == '__main__':
    unittest.main()
