# Space Man bot

Mirrors your iPhone on the PC, watches the game, and taps ◀ / ▶ to move the
astronaut to a safe column before the ceiling slams.

## Run it
Double-click `start.bat`.

## First-time phone setup
1. Install **Apple Devices** (Microsoft Store) or iTunes so Windows has the iPhone USB driver.
2. Plug in the iPhone, unlock it, tap **Trust** on the phone.
3. Turn on **Developer Mode**: Settings → Privacy & Security → Developer Mode (the phone restarts).
   If the option is missing, run once:
   `"%LOCALAPPDATA%\spacebot\venv\Scripts\pymobiledevice3.exe" amfi reveal-developer-mode`
4. The phone must be on **iOS 27 or newer** (the screen-mirroring service the bot uses is new in iOS 27).

## Using it
1. Open Space Man on the phone.
2. **Connect iPhone** (try `userspace` first; it needs no admin rights).
   If it can't connect, pick `tunneld`, and in an **admin** PowerShell run:
   `& "$env:LOCALAPPDATA\spacebot\venv\Scripts\pymobiledevice3.exe" remote tunneld`
   then press Connect again.
3. Press **Tap left / Tap right** and check the astronaut moves on the phone.
4. **Start bot**, then start a game.

## How it decides
* 9 columns. For each one it measures the gap between the bottom of the
  ceiling block (yellow/black stripe) and the top of the floor pillar.
* The whole ceiling drops the same distance, so more gap = safer.
* It moves to the **nearest** column whose gap is at least the *Safe room*
  setting (415 px by default). If none is that big, it goes to the biggest gap.
  Later levels are faster, so nearer beats roomier.
* It acts the moment a new layout settles; it doesn't wait for the sirens.

## Tuning
* **Gap between taps**: lower = faster moves. If the game drops taps, raise it.
* **Safe room**: if the astronaut gets crushed in columns the bot picked,
  raise it; if it runs too far and is late, lower it.

## Files
* `vision.py`: reads the board from a frame
* `bot.py`: picks the target column and sends taps
* `phone.py`: iPhone screen stream + taps (pymobiledevice3)
* `app.py`: the window
* `simulate.py`, `test_vision.py`, `test_stream.py`: offline tests against a recording

## Sharing it: loader (SpaceManBot.exe) and keys

Your friend doesn't need Python:

1. Send them `SpaceManBot-Setup.exe` (from the latest GitHub release: https://github.com/Zerperper/space-man-bot/releases/latest).
   They double-click it; it downloads the bot into `%LOCALAPPDATA%\SpaceManBot`, adds a desktop shortcut and opens it.
2. The first time, it shows their PC's ID. On this PC run `Make Key.bat`, paste that ID, and send them the `SM1-...` key
   it prints. It's saved in `%APPDATA%\SpaceManBot\license.key`, so it's only asked for once.
3. They press **Set up this PC (download everything)**: iPhone driver, firewall rule, desktop shortcut, phone check
   (Developer Mode). Windows asks for admin: click Yes. Then **Connect iPhone**.

New versions: bump `version.py`, build, and publish a GitHub release with `SpaceManBot.zip`; their bot shows an orange
Update button and installs it itself.

Keys are signed with `license\private_key.pem`, which only exists on this PC and is never committed or bundled.
Keep a backup of that folder. `keygen.py any 0` makes a key that works on every PC.

Build: `python -m PyInstaller spacemanbot.spec --noconfirm` gives `dist\SpaceManBot\` (zip that folder for a release).
