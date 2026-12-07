"""VoxCAT window and command line."""
import argparse
import asyncio
import queue
import sys
import threading
import time
import traceback

from . import __version__, firmware, ota

RISK = ('VoxCAT replaces the firmware of your BS-50. It has been tested on one microphone, on firmware '
        'build 58 only. If the update is interrupted or the microphone does not accept it, the microphone '
        'may stop working and there is no known way to recover it. You do this at your own risk. '
        'VoxCAT is not made by, or affiliated with, BTECH.')
BEFORE = ('Before you start: charge the microphone fully and switch it on. Turn Bluetooth OFF on your '
          'phone. Keep the microphone within a metre of this computer. Do not key the radio. '
          'The update takes about 10 minutes.')


MIN_RSSI = -70


def self_test(data, log):
    """Run the whole transfer against a simulated microphone. No Bluetooth."""
    async def run():
        q, got = asyncio.Queue(), bytearray()
        state = {'left': 0}

        async def send(p):
            if p[0] == 0xa0:
                state['left'] = int.from_bytes(p[6:10], 'little')
                chunk = p[10:]
            else:
                chunk = p[2:]
            got.extend(chunk)
            state['left'] -= len(chunk)
            if state['left'] == 0:
                q.put_nowait(b'\x90\x00\x00')
                if len(got) == len(data):
                    q.put_nowait(b'\x90\x00\xff')
        await ota.transfer(send, q, data, delay=0)
        if bytes(got) != data:
            raise ota.OtaError('simulated transfer did not reproduce the image')
    asyncio.run(run())
    log('Simulated transfer: pass. No Bluetooth was used.')


def run_job(kind, log, progress, choose, confirm, source=None):
    image, name = firmware.build(kind, log, source)
    self_test(image, log)

    def report(i, total):
        if i == 1 or i % 25 == 0 or i == total:
            log(f'Block {i} of {total} acknowledged')
        progress(i, total)

    async def go():
        hits = await ota.scan(log)
        if not hits:
            raise ota.OtaError('no BS-50 found. Switch the microphone on, turn phone Bluetooth off, '
                               'keep it close, and try again.')
        device = choose(hits)
        if device is not None:
            rssi = next(r for d, _, r in hits if d is device)
            if rssi < MIN_RSSI:
                raise ota.OtaError(f'the Bluetooth signal is too weak ({rssi} dBm). Put the microphone right next '
                                   'to the computer or its Bluetooth adapter and try again. Nothing was written.')
        if device is None:
            raise ota.OtaError('cancelled; nothing was written')
        await ota.flash(device, image, log, report, lambda: confirm(name))
    asyncio.run(go())
    log(f'Done: {name}. Switch the microphone off and on, and check that it starts.')


def cli(args):
    def log(text):
        print(text, flush=True)
    if args.command == 'check':
        try:
            for kind in ('stock', 'echocat'):
                image, name = firmware.build(kind, log, args.stock)
                self_test(image, log)
        except Exception as exc:
            log(f'STOPPED: {type(exc).__name__}: {exc}')
            return 1
        log('Check complete. Nothing was sent to any device.')
        return 0
    print(RISK, '\n\n', BEFORE, '\n', sep='')

    def choose(hits):
        if len(hits) == 1:
            return hits[0][0]
        for i, (d, n, r) in enumerate(hits, 1):
            print(f'{i}. {n}  {d.address}  {r} dBm')
        pick = input('More than one BS-50 found. Number of yours (blank to cancel): ').strip()
        return hits[int(pick) - 1][0] if pick.isdigit() and 0 < int(pick) <= len(hits) else None

    def confirm(name):
        return input(f'Ready to write "{name}". Type FLASH to start: ') == 'FLASH'

    def progress(i, total):
        pass
    try:
        run_job('echocat' if args.command == 'install' else 'stock', log, progress, choose, confirm, args.stock)
    except (Exception, KeyboardInterrupt) as exc:
        log(f'STOPPED: {type(exc).__name__}: {exc}')
        log('Do not try again straight away. Note what the microphone shows and ask for help.')
        return 1
    return 0


class Window:
    def __init__(self):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root = root = tk.Tk()
        root.title(f'VoxCAT {__version__}')
        root.geometry('760x640')
        root.minsize(620, 520)
        self.events = queue.Queue()
        self.busy = False
        f = ttk.Frame(root, padding=16)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='VoxCAT', font=('', 20, 'bold')).pack(anchor='w')
        ttk.Label(f, text='ECHOCAT firmware loader for the BTECH BS-50 (firmware build 58)').pack(anchor='w')
        ttk.Label(f, text=RISK, wraplength=710, foreground='#a00000').pack(anchor='w', pady=(12, 6))
        ttk.Label(f, text=BEFORE, wraplength=710).pack(anchor='w', pady=(0, 8))
        self.agree = tk.BooleanVar()
        ttk.Checkbutton(f, text='I understand the risk and this is my own microphone', variable=self.agree,
                        command=self.refresh).pack(anchor='w')
        row = ttk.Frame(f)
        row.pack(fill='x', pady=10)
        self.install = ttk.Button(row, text='Install ECHOCAT firmware', command=lambda: self.start('echocat'))
        self.install.pack(side='left')
        self.restore = ttk.Button(row, text='Restore original firmware', command=lambda: self.start('stock'))
        self.restore.pack(side='left', padx=8)
        ttk.Button(row, text='Save log', command=self.save).pack(side='right')
        self.status = tk.StringVar(value='Ready. Nothing has been written.')
        ttk.Label(f, textvariable=self.status, wraplength=710).pack(anchor='w')
        self.bar = ttk.Progressbar(f, maximum=100)
        self.bar.pack(fill='x', pady=6)
        self.text = tk.Text(f, height=12, wrap='word', state='disabled')
        self.text.pack(fill='both', expand=True)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.refresh()
        root.after(80, self.drain)

    def refresh(self):
        state = 'normal' if self.agree.get() and not self.busy else 'disabled'
        self.install.configure(state=state)
        self.restore.configure(state=state)

    def close(self):
        from tkinter import messagebox
        if self.busy and not messagebox.askyesno('VoxCAT', 'An update may be running. Closing now can leave '
                                                 'the microphone unusable. Close anyway?'):
            return
        self.root.destroy()

    def log(self, text):
        self.events.put(('log', str(text)))

    def ask(self, fn):
        """Run fn on the window thread from the worker thread and return its result."""
        box = queue.Queue()
        self.events.put(('ask', (fn, box)))
        return box.get()

    def choose(self, hits):
        from tkinter import messagebox, simpledialog
        if len(hits) == 1:
            d, n, r = hits[0]
            ok = self.ask(lambda: messagebox.askyesno('VoxCAT', f'Found {n} ({d.address}). Is this your microphone?'))
            return d if ok else None
        lines = '\n'.join(f'{i}. {n}  {d.address}  {r} dBm' for i, (d, n, r) in enumerate(hits, 1))
        pick = self.ask(lambda: simpledialog.askinteger('VoxCAT', 'More than one BS-50 found. Switch the others '
                                                        'off, or enter the number of yours:\n\n' + lines,
                                                        minvalue=1, maxvalue=len(hits)))
        return hits[pick - 1][0] if pick else None

    def confirm(self, name):
        from tkinter import messagebox
        return self.ask(lambda: messagebox.askyesno(
            'VoxCAT', f'Ready to write:\n\n{name}\n\nThis takes about 10 minutes. Do not switch off the '
            'microphone or the computer, and do not let the computer sleep.\n\nStart now?'))

    def start(self, kind):
        if self.busy:
            return
        self.busy = True
        self.refresh()
        self.bar.configure(value=0)
        self.status.set('Working. Do not close this window.')

        def worker():
            try:
                run_job(kind, self.log, lambda i, t: self.events.put(('progress', (i, t))), self.choose, self.confirm)
                self.events.put(('done', 'Finished. Switch the microphone off and on, and check that it starts.'))
            except Exception as exc:
                self.log(f'STOPPED: {type(exc).__name__}: {exc}')
                self.log(traceback.format_exc())
                self.events.put(('done', f'Stopped: {exc} Do not try again straight away; save the log and ask for help.'))
        threading.Thread(target=worker, daemon=True).start()

    def save(self):
        from tkinter import filedialog
        p = filedialog.asksaveasfilename(defaultextension='.txt', initialfile='voxcat-log.txt')
        if p:
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(self.text.get('1.0', 'end-1c'))

    def drain(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == 'log':
                    self.text.configure(state='normal')
                    self.text.insert('end', time.strftime('%H:%M:%S ') + value + '\n')
                    self.text.see('end')
                    self.text.configure(state='disabled')
                elif kind == 'progress':
                    i, total = value
                    self.bar.configure(value=100 * i / total)
                    self.status.set(f'Writing block {i} of {total}. Do not switch anything off.')
                elif kind == 'ask':
                    fn, box = value
                    box.put(fn())
                elif kind == 'done':
                    self.busy = False
                    self.status.set(value)
                    self.refresh()
        except queue.Empty:
            pass
        self.root.after(80, self.drain)


def main(argv=None):
    p = argparse.ArgumentParser(prog='voxcat', description=__doc__)
    p.add_argument('command', nargs='?', choices=('install', 'restore', 'check'),
                   help='install: ECHOCAT firmware. restore: original firmware. check: build and verify only, '
                        'no Bluetooth. With no command the window opens.')
    p.add_argument('--stock', help='use this copy of the stock firmware instead of downloading it')
    p.add_argument('--version', action='version', version=__version__)
    args = p.parse_args(argv)
    if args.command:
        return cli(args)
    Window().root.mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
