# VoxCAT

VoxCAT puts ECHOCAT firmware on a BTECH BS-50 speaker-microphone, and puts the original firmware back.

With ECHOCAT firmware the BS-50 screen shows what the ECHOCAT app sends it (spot, frequency, mode),
the rocker steps through spots, and the PTT button keys your radio through ECHOCAT.

VoxCAT does three things:

1. Downloads the original BS-50 firmware (build 58) from the manufacturer's update server and checks it.
2. Applies the ECHOCAT changes to it on your computer and checks the result.
3. Sends the result to the microphone over Bluetooth. Or sends the original, unchanged, to go back.

VoxCAT is not made by, or affiliated with, BTECH. This repository contains no BTECH firmware.

## Beta

VoxCAT is a beta for testers. What has been proven so far, all on one microphone:

| Computer | State on 2026-12-07 |
|---|---|
| Linux (Raspberry Pi, BlueZ 5.82), command line | Full update completed |
| Windows | One attempt on a PC with a very weak Bluetooth signal stopped early. The microphone was unharmed and was recovered (see "If something goes wrong"). No complete update yet. |
| macOS | Not yet run |

If you test, please open an issue and tell us: your computer and operating system, whether the update
finished, and the saved log. A report that it worked is as useful as a report that it did not.

## Read this first

- Replacing firmware can go wrong. If the update is interrupted, or the microphone does not accept it,
  the microphone may stop working. **There is no known way to recover a microphone that will not start.**
  You do this at your own risk.
- It has been tested on one microphone. Going to ECHOCAT firmware and back to the original has worked
  every time on that microphone from a Linux computer.
- By using VoxCAT you accept that risk. Nobody can promise to repair or replace a microphone.
- It is for a BS-50 on firmware **build 58** only. If you are not sure which build you have, stop and ask.

## What you need

- A BTECH BS-50, fully charged.
- A computer **with Bluetooth** (Bluetooth 4.0 or newer, called Bluetooth Low Energy). Most laptops have
  it. A desktop PC without Bluetooth needs a USB Bluetooth adapter.
  - Windows 10 or 11
  - macOS 12 or newer
  - Linux with BlueZ 5.55 or newer
- An internet connection for the first run (about 1.5 MB is downloaded).
- About 15 minutes in which the computer will not go to sleep.

## Install ECHOCAT firmware

1. Download VoxCAT for your computer from the Releases page of this repository and open it.
   If the Releases page is still empty, the packaged downloads are not published yet: use
   "Running from source" further down.
   - Windows: `VoxCAT-windows.exe`. If Windows shows "Windows protected your PC", choose More info, then Run anyway.
   - macOS: `VoxCAT-macos.zip`. Unzip it, right-click VoxCAT, choose Open, then Open again. Allow Bluetooth when asked.
   - Linux: `VoxCAT-linux`. Make it executable (`chmod +x VoxCAT-linux`) and run it.
2. **Turn Bluetooth off on your phone.** If the phone is connected to the microphone, the update cannot start.
3. Switch the microphone on and put it next to the computer.
4. Plug the computer into power. Do not let it sleep.
5. In VoxCAT, tick "I understand the risk and this is my own microphone".
6. Click **Install ECHOCAT firmware**.
7. When VoxCAT shows the microphone it found, confirm it is yours. If more than one BS-50 is in range,
   switch the others off.
   VoxCAT will not start if the Bluetooth signal is weak. Move the microphone right next to the
   computer, or to its Bluetooth adapter, and try again.
8. Confirm the start. The update takes about 10 minutes. Do not touch the microphone, do not close
   VoxCAT, do not switch anything off.
9. When VoxCAT says it has finished, switch the microphone off and on. The start-up screen shows the
   cat and the word ECHOCAT.
10. Turn Bluetooth back on on your phone and open ECHOCAT.

## Go back to the original firmware

Do the same steps, and at step 6 click **Restore original firmware**. When it has finished and you
switch the microphone off and on, the start-up screen shows the BTECH logo.

VoxCAT keeps a copy of the original firmware in a folder called `VoxCAT` in your home folder
(`BTECH-BS-50-build58-be-80.fot`). Keep that file. If the download address ever stops working, that
copy is your way back.

## If something goes wrong

- **"No BS-50 found"**: the microphone is off, too far away, or connected to your phone. Turn phone
  Bluetooth off, switch the microphone off and on, and try again. Nothing was written.
- **VoxCAT stops with a message before the transfer starts**: nothing was written. Save the log and
  open an issue.
- **VoxCAT stops during the transfer**: leave the microphone switched on and save the log (Save log
  button). The one time this happened in testing, the microphone carried on working with the firmware
  it already had. Move the microphone closer to the computer and follow the next item.
- **"The microphone is holding an interrupted update"**: nothing was written. The microphone
  remembers the update that was cut short. To clear it, run the *other* update first and let it
  finish, then run the one you wanted. Example: Install was interrupted, so run Restore original
  firmware to the end, then Install ECHOCAT firmware. This is how the test microphone was recovered.
- If you are stuck, open an issue with the log attached and say what the microphone's screen shows.

## How VoxCAT keeps you safe

- The original firmware is accepted only if its SHA-256 is
  `72fec1968ed2cf23a24d7643df821183d43a15ffffe86fed398162e67a58565f`.
- The ECHOCAT firmware is accepted only if, after patching, its SHA-256 is
  `73f53432333a589e512733158831b0b8a203639b8dc55e276d51a9d0f7d6bb83`. That is the exact image tested
  on hardware.
- Before any firmware is written VoxCAT checks that the device offers the BS-50 update service, that
  the Bluetooth link can carry the packet size the update needs, and that the microphone agrees to the
  transfer settings. If any check fails, nothing is written.
- Any unexpected reply stops the transfer. VoxCAT never retries by itself.

## Running from source

Use this if there is no packaged download for your computer yet. You need Python 3.10 or newer.

### 1. Install Python if you do not have it

Check first. Open a terminal (Windows: PowerShell; macOS: Terminal) and type `python --version`
(on macOS and Linux, `python3 --version`). If it prints 3.10 or higher, skip to step 2.

- **Windows:** download the installer from https://www.python.org/downloads/ and run it. On its first
  screen tick **Add python.exe to PATH**, then choose Install Now. Close and reopen PowerShell.
- **macOS:** download the macOS installer from https://www.python.org/downloads/ and run it.
- **Linux (Debian, Ubuntu, Raspberry Pi OS):**
  `sudo apt install python3 python3-venv python3-pip python3-tk bluez`

### 2. Get VoxCAT

On this repository's page choose Code, then Download ZIP, and unzip it. Open a terminal in the
unzipped folder (the one that contains `run_voxcat.py`).

### 3. Install what VoxCAT needs and start it

Windows:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run_voxcat.py
```

macOS and Linux:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_voxcat.py
```

The VoxCAT window opens. Carry on from step 2 of "Install ECHOCAT firmware" above. On macOS, allow
the terminal to use Bluetooth when asked.

### Other commands

Put these after `run_voxcat.py`:

- `check`: download, build and verify only. No Bluetooth. A good first test.
- `install`: ECHOCAT firmware from the command line, without the window.
- `restore`: original firmware from the command line.
- `--stock <file>`: use your own copy of the original firmware instead of downloading it.

Tests: `python -m unittest discover tests`

## What is in the patch

`voxcat/patches/echocat-r2.json` lists the bytes VoxCAT changes and where. It was written for BS-50
firmware build 58 and works on nothing else.

## Author and licence

Casey Stanton, K3SBP. Part of the POTACAT family (https://potacat.com).

Licensed under the Apache License, Version 2.0; see `LICENSE`. BTECH and BS-50 are names of their
owner and are used here only to say what the software works with.
