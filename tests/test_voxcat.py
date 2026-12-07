"""Offline tests. Run: python -m unittest discover tests. No Bluetooth, no device."""
import asyncio
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voxcat import app, firmware, ota

STOCK = os.environ.get('VOXCAT_STOCK') or str(firmware.data_dir() / firmware.STOCK_NAME)


class Transfer(unittest.TestCase):
    def test_simulated_transfer(self):
        app.self_test(os.urandom(5000), lambda *_: None)

    def test_bad_status_stops(self):
        for raw in (b'\x90\x00\x40', b'\x90\x00\xff', b'\x92\x00\x00'):
            q, sent = asyncio.Queue(), []

            async def send(p):
                sent.append(p)
                if len(sent) == 3:
                    q.put_nowait(raw)
            with self.assertRaises(ota.OtaError):
                asyncio.run(ota.transfer(send, q, bytes(4096), delay=0))
            self.assertEqual(len(sent), 3)

    def test_packet_count(self):
        self.assertEqual(sum(len(p) for _, p in ota.packet_blocks(bytes(firmware.SIZE))), 4371)

    def test_names(self):
        self.assertTrue(ota.looks_like_bs50('BS-50'))
        self.assertFalse(ota.looks_like_bs50('Headset'))


class Patch(unittest.TestCase):
    def test_patch_has_fixed_target(self):
        p = firmware.load_patch()
        self.assertEqual(p['stock_sha256'], firmware.STOCK_SHA256)
        self.assertEqual(p['output_sha256'], '71624ef1c3c9ae9e1479a3724774258b4c18c9271d7b701f513468a69a118a45')

    @unittest.skipUnless(Path(STOCK).exists(), 'stock firmware not present; run "voxcat check" first')
    def test_build(self):
        stock = Path(STOCK).read_bytes()
        image = firmware.apply_patch(stock, firmware.load_patch())
        self.assertEqual(len(image), firmware.SIZE)
        damaged = bytearray(stock)
        damaged[0x5000] ^= 1
        with self.assertRaises(firmware.FirmwareError):
            firmware.apply_patch(bytes(damaged), firmware.load_patch())
        bad = firmware.load_patch()
        bad['sections'][0][0][1] = '00' * 4
        with self.assertRaises(firmware.FirmwareError):
            firmware.apply_patch(stock, bad)


if __name__ == '__main__':
    unittest.main()
