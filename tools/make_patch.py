#!/usr/bin/env python3
"""Maintainer tool: write a VoxCAT patch file from a stock image and a finished image.

The patch holds only the bytes that differ, at their offsets in the decoded sections. It holds no
bytes of the stock firmware. Usage: make_patch.py stock.fot patched.fot out.json "description"
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from voxcat import firmware as fw

stock, new = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes()
assert fw.sha256(stock) == fw.STOCK_SHA256
fw.verify_outer(new)
sections = []
for s in fw.SECTIONS:
    a = b''.join(fw.read_block(stock, s, i) for i in range(s.count))
    b = b''.join(fw.read_block(new, s, i) for i in range(s.count))
    runs, i = [], 0
    while i < len(a):
        if a[i] != b[i]:
            j = i
            while j < len(a) and a[j] != b[j]:
                j += 1
            runs.append([i, b[i:j].hex()])
            i = j
        else:
            i += 1
    sections.append(runs)
patch = {'format': 1, 'name': sys.argv[4], 'stock_sha256': fw.STOCK_SHA256,
         'output_sha256': fw.sha256(new), 'sections': sections}
assert fw.apply_patch(stock, patch) == new
Path(sys.argv[3]).write_text(json.dumps(patch, separators=(',', ':')) + '\n', newline='\n')
print('runs', [len(r) for r in sections], 'bytes', [sum(len(h) // 2 for _, h in r) for r in sections])
