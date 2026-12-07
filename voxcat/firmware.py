"""Fetch the stock BS-50 build 58 firmware, check it, and build the ECHOCAT image from it.

Nothing here talks to Bluetooth. Every image is identified by SHA-256 before it is used.
"""
import binascii
import hashlib
import json
import struct
import urllib.request
from collections import namedtuple
from pathlib import Path

STOCK_URL = 'https://pubdatas.oss-cn-shenzhen.aliyuncs.com/firmware/v58/be-80.fot'
STOCK_SHA256 = '72fec1968ed2cf23a24d7643df821183d43a15ffffe86fed398162e67a58565f'
SIZE = 0x16c400
STOCK_NAME = 'BTECH-BS-50-build58-be-80.fot'
PATCH = Path(__file__).resolve().parent / 'patches' / 'echocat-r1.json'

Section = namedtuple('Section', 'table payload count seed')
SECTIONS = (Section(0x200, 0x1400, 2109, 0x8F012F81), Section(0x108e00, 0x109600, 777, 0))
BLOCK = 512
HEADERS = (0, 0x16b200)
PAYLOAD = (0x200, 0x16b200)
TRAILER = (0x16b400, 0x16b600)


class FirmwareError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def data_dir():
    d = Path.home() / 'VoxCAT'
    d.mkdir(exist_ok=True)
    return d


def _scramble(data, key):
    out = bytearray()
    for b in data:
        out.append(b ^ (key & 255))
        for _ in range(8):
            key = (key >> 1) ^ (0xA3000000 if key & 1 else 0)
    return bytes(out)


def _block_crc(block, index):
    return binascii.crc_hqx(block, index + 1)


def read_block(image, section, index):
    c = struct.unpack_from('<H', image, section.table + 16 + 2 * index)[0]
    start = section.payload + BLOCK * index
    block = _scramble(image[start:start + BLOCK], section.seed ^ c)
    if _block_crc(block, index) != c:
        raise FirmwareError(f'block checksum mismatch at {start:#x}')
    return block


def _write_block(image, section, index, block):
    c = _block_crc(block, index)
    struct.pack_into('<H', image, section.table + 16 + 2 * index, c)
    start = section.payload + BLOCK * index
    image[start:start + BLOCK] = _scramble(block, section.seed ^ c)


def _crc(data):
    return binascii.crc_hqx(data, 0xffff)


def verify_outer(image):
    """Check the container layout and its three outer checksums."""
    if len(image) != SIZE or image[:4] != b'FOT\0':
        raise FirmwareError('not a BS-50 firmware file')
    if image[:0x200] != image[HEADERS[1]:HEADERS[1] + 0x200]:
        raise FirmwareError('header copies differ')
    payload, trailer = _crc(image[slice(*PAYLOAD)]), _crc(image[slice(*TRAILER)])
    for h in HEADERS:
        got = [struct.unpack_from('<H', image, h + f)[0] for f in (0x3c, 0x38, 0xfe)]
        if got != [payload, trailer, _crc(image[h:h + 0xfe])]:
            raise FirmwareError('outer checksum mismatch')


def check_stock(image):
    if sha256(image) != STOCK_SHA256:
        raise FirmwareError('this is not the stock BS-50 build 58 firmware (SHA-256 differs)')
    verify_outer(image)


def load_patch(path=PATCH):
    return json.loads(Path(path).read_text())


def apply_patch(stock, patch):
    """Return the patched image. Fails unless the result has exactly the SHA-256 the patch names."""
    if patch.get('format') != 1 or patch['stock_sha256'] != STOCK_SHA256:
        raise FirmwareError('patch file is not for this firmware')
    check_stock(stock)
    image = bytearray(stock)
    for section, runs in zip(SECTIONS, patch['sections']):
        blocks = {}
        for offset, hexbytes in runs:
            new = bytes.fromhex(hexbytes)
            if offset < 0 or offset + len(new) > section.count * BLOCK:
                raise FirmwareError('patch offset out of range')
            for k, value in enumerate(new, offset):
                i = k // BLOCK
                if i not in blocks:
                    blocks[i] = bytearray(read_block(stock, section, i))
                blocks[i][k % BLOCK] = value
        for i, block in blocks.items():
            _write_block(image, section, i, bytes(block))
    payload = _crc(image[slice(*PAYLOAD)])
    for h in HEADERS:
        struct.pack_into('<H', image, h + 0x3c, payload)
        struct.pack_into('<H', image, h + 0xfe, _crc(image[h:h + 0xfe]))
    image = bytes(image)
    verify_outer(image)
    if sha256(image) != patch['output_sha256']:
        raise FirmwareError('patched firmware does not match the expected SHA-256; nothing will be flashed')
    return image


def fetch_stock(log=print, source=None):
    """Return the stock image: from `source`, from the saved copy, or downloaded and saved."""
    saved = data_dir() / STOCK_NAME
    if source:
        data = Path(source).read_bytes()
        check_stock(data)
        log(f'Stock firmware read from {source}')
    elif saved.exists():
        data = saved.read_bytes()
        check_stock(data)
        log(f'Stock firmware read from {saved}')
        return data
    else:
        log(f'Downloading stock firmware from {STOCK_URL}')
        request = urllib.request.Request(STOCK_URL, headers={'User-Agent': 'VoxCAT'})
        data = None
        for attempt in range(1, 9):
            try:
                with urllib.request.urlopen(request, timeout=10) as response:
                    data = response.read(SIZE + 1)
                break
            except OSError as exc:
                log(f'Download attempt {attempt} of 8 failed: {exc}')
        if data is None:
            raise FirmwareError('could not download the stock firmware. Download it in a web browser from '
                                f'{STOCK_URL} and save it as {saved}, then try again. Nothing was written.')
        check_stock(data)
    if not saved.exists():
        saved.write_bytes(data)
        log(f'Stock firmware saved to {saved}. Keep this file: it is your way back to stock.')
    return data


def build(kind, log=print, source=None):
    """kind is 'echocat' or 'stock'. Returns (image, description)."""
    stock = fetch_stock(log, source)
    log(f'Stock firmware SHA-256 {STOCK_SHA256}: verified')
    if kind == 'stock':
        return stock, 'original BTECH firmware, build 58'
    patch = load_patch()
    image = apply_patch(stock, patch)
    log(f'ECHOCAT firmware built, SHA-256 {patch["output_sha256"]}: verified')
    return image, patch['name']
