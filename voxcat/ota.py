"""Send a firmware image to a BS-50 over Bluetooth LE.

The sequence and timing are the ones proven on hardware. Anything unexpected stops the transfer;
nothing is retried automatically.
"""
import asyncio
import hashlib
import struct

TX = '0000ff15-0000-1000-8000-00805f9b34fb'
RX = '0000ff14-0000-1000-8000-00805f9b34fb'
BLOCK, PACKET = 1024, 509
PACKET_DELAY = 0.15
KNOWN_OTA_VERSIONS = (784, 880)
MTU_WAIT = 15


class OtaError(Exception):
    pass


def parse_negotiation(raw):
    if len(raw) != 14 or raw[0] != 0x91 or raw[2] != 2:
        raise OtaError('unexpected negotiation reply: ' + raw.hex(' '))
    offset, block, packet, allowed = struct.unpack_from('<IIHB', raw, 3)
    if allowed != 1:
        raise OtaError('the microphone refused the update: ' + raw.hex(' '))
    return offset, block, packet


def packet_blocks(data, seq=3):
    for offset in range(0, len(data), BLOCK):
        block = data[offset:offset + BLOCK]
        head = struct.pack('<BBII', 0xa0, seq, offset, len(block))
        n = min(len(block), PACKET - len(head))
        packets = [head + block[:n]]
        seq = (seq + 1) & 255
        while n < len(block):
            chunk = block[n:n + PACKET - 2]
            packets.append(bytes([0x20, seq]) + chunk)
            seq = (seq + 1) & 255
            n += len(chunk)
        yield offset, packets


def _status(raw):
    if len(raw) != 3 or raw[0] != 0x90 or raw[2] not in (0x00, 0xff):
        raise OtaError('unexpected reply during transfer: ' + raw.hex(' '))
    return raw[2]


async def transfer(send, queue, data, delay=PACKET_DELAY, progress=None):
    total = (len(data) + BLOCK - 1) // BLOCK
    for i, (_, packets) in enumerate(packet_blocks(data), 1):
        for j, payload in enumerate(packets):
            if not queue.empty():
                raise OtaError('unexpected reply before the block was complete: ' + queue.get_nowait().hex(' '))
            await send(payload)
            if j < len(packets) - 1 and delay:
                await asyncio.sleep(delay)
        final = i == total
        code = _status(await asyncio.wait_for(queue.get(), 60 if final else 10))
        if code == 0xff and not final:
            raise OtaError('the microphone reported success before the whole file was sent')
        if progress:
            progress(i, total)
        if final:
            if code == 0:
                code = _status(await asyncio.wait_for(queue.get(), 60))
            if code != 0xff:
                raise OtaError('the microphone did not report final success')
            return
        if delay:
            await asyncio.sleep(delay)


def looks_like_bs50(name):
    n = (name or '').lower().replace(' ', '')
    return 'bs-50' in n or 'bs50' in n


async def scan(log=print, timeout=20):
    """Return [(device, name, rssi)] for advertisers whose name looks like a BS-50, strongest first."""
    from bleak import BleakScanner
    log(f'Scanning for a BS-50 for {timeout} seconds')
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    hits = []
    for device, adv in found.values():
        name = adv.local_name or device.name or ''
        if looks_like_bs50(name):
            hits.append((device, name, adv.rssi))
            log(f'Found {name} at {device.address}, signal {adv.rssi} dBm')
    hits.sort(key=lambda h: -h[2])
    return hits


async def flash(device, data, log=print, progress=None, confirm=None):
    """Flash `data` to `device`. `confirm()` is asked once, after every check and before the first block."""
    from bleak import BleakClient
    queue = asyncio.Queue()

    def received(_, value):
        raw = bytes(value)
        if len(raw) != 3 or raw[0] != 0x90 or raw[2] != 0:
            log('RX ' + raw.hex(' '))
        queue.put_nowait(raw)

    async with BleakClient(device, timeout=45) as client:
        tx = client.services.get_characteristic(TX)
        rx = client.services.get_characteristic(RX)
        if (tx is None or rx is None or 'write-without-response' not in tx.properties
                or 'notify' not in rx.properties):
            raise OtaError('this device does not offer the BS-50 update service; nothing was sent')
        # Windows reports the 20-byte default until its packet-size exchange finishes, which can
        # be some seconds after the connection is up. Wait for it before deciding.
        limit = getattr(tx, 'max_write_without_response_size', PACKET)
        waited = 0.0
        while limit < PACKET and waited < MTU_WAIT:
            if not waited:
                log(f'Connected. The link reports {limit}-byte packets so far; waiting up to '
                    f'{MTU_WAIT} seconds for the larger size')
            await asyncio.sleep(0.5)
            waited += 0.5
            limit = getattr(tx, 'max_write_without_response_size', PACKET)
        log(f'Connected. Largest packet this link allows: {limit} bytes')
        if limit < PACKET:
            raise OtaError(f'this Bluetooth link only allows {limit}-byte packets and the update needs '
                           f'{PACKET}; nothing was sent')
        await client.start_notify(rx, received)

        async def send(payload):
            await client.write_gatt_char(tx, payload, response=False)

        async def query(payload, opcode, seq, subtype=None):
            log('TX ' + payload.hex(' '))
            await send(payload)
            raw = await asyncio.wait_for(queue.get(), 10)
            if raw[:2] != bytes([opcode, seq]) or (subtype is not None and raw[2:3] != bytes([subtype])):
                raise OtaError('unexpected reply: ' + raw.hex(' '))
            return raw

        await send(bytes.fromhex('ccaa55ee1219e4'))
        await asyncio.sleep(1)
        await query(bytes.fromhex('92000100030004000600'), 0x92, 0)
        version = await query(bytes.fromhex('910101'), 0x91, 1, 1)
        if len(version) != 5 or int.from_bytes(version[3:5], 'little') not in KNOWN_OTA_VERSIONS:
            raise OtaError('unknown update protocol version; nothing was written')
        reply = await query(bytes.fromhex('9102020000') + hashlib.md5(data).digest()[:4], 0x91, 2, 2)
        offset, block, packet = parse_negotiation(reply)
        if offset and (block, packet) == (BLOCK, PACKET):
            raise OtaError('the microphone is holding an interrupted update of this same firmware '
                           f'(it asked to resume at byte {offset}). Nothing was written. To clear it, run the '
                           'OTHER update first (Restore if you wanted Install, Install if you wanted Restore), '
                           'let it finish, then run this one again.')
        if (offset, block, packet) != (0, BLOCK, PACKET):
            raise OtaError(f'unexpected transfer settings (offset {offset}, block {block}, packet {packet}); '
                           'nothing was written')
        if confirm and not confirm():
            raise OtaError('cancelled before any firmware was written')
        log('Starting transfer. Do not switch off the microphone or the computer.')
        await asyncio.sleep(2)
        await transfer(send, queue, data, progress=progress)
        log('The microphone reported that the update is complete.')
