# Christmas 2026

A self-contained pygame screensaver for the HX-C149HAX01.1 14.5-inch
ultra-wide touch display (2560×720, 60 Hz), built for a Raspberry Pi 4 or 5
and developed on Windows.

![Christmas 2026 screensaver preview](docs/christmas26.png)

A midnight rooftop lounge in a flat, colour-blocked style: a balcony with
glass doors, a mid-century armchair, a ginger cat asleep on a chunky knit
blanket, a steaming mug of hot chocolate and a small geometric Christmas
tree, overlooking snowy city rooftops, a towering city Christmas tree and an
elevated monorail.

What moves:

- **Snow** - small crisp flakes fall behind the furniture in two to four
  layers; large soft flakes drift in front of everything.
- **Lights** - the fairy lights on the railing, the tabletop tree and the
  city tree pulse on their own rhythms; their reflections sway across the
  door glass.
- **The cat** - breathes slowly and flicks an ear now and then.
- **Steam** - thin wisps curl up from the mug and fade.
- **Monorail** - glides along the elevated track every 30 seconds, passing
  behind the nearer buildings.
- **Santa** - crosses the sky with his reindeer at a random moment between
  30 and 300 seconds apart.
- **The clock** - the scene follows the system clock through the whole day.

Everything is procedural, so no image assets are required. The only
dependency is pygame, on Python 3.9 or newer.

## Raspberry Pi

These steps assume Raspberry Pi OS with the Wayland desktop and the display
already working at 2560×720.

### 1. Install

On a fresh system, install the prerequisites first:

```bash
sudo apt update
sudo apt install -y git python3-venv python3-pip libsdl2-2.0-0
```

Clone the repository and create its virtual environment:

```bash
git clone https://github.com/CustomDeedsAustralia/christmas26-screensaver.git ~/HX-C149HAX01.1-14.5-Screensavers/christmas26
cd ~/HX-C149HAX01.1-14.5-Screensavers/christmas26
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The folder name matters only for the systemd service in step 4, which
expects this path.

### 2. Run

From a terminal on the Pi desktop:

```bash
cd ~/HX-C149HAX01.1-14.5-Screensavers/christmas26
source .venv/bin/activate
python3 christmas26_screensaver.py --fullscreen --fps 30 --detail low --render-scale 0.5
```

Press **Esc** or **Q** to quit.

Use `--fullscreen` on the Pi. It is required whenever the display uses
compositor scaling, and it hides the desktop panel.

### 3. Pick a performance profile

On the tested Pi 4, the recommended command is the half-resolution profile
below. It avoids a full-resolution pygame / SDL surface-lock path seen on
that hardware and is the safest starting point.

| Hardware | Command |
|----------|---------|
| Raspberry Pi 4 (recommended) | `python3 christmas26_screensaver.py --fullscreen --fps 30 --detail low --render-scale 0.5` |
| Raspberry Pi 5 or a PC | `python3 christmas26_screensaver.py --fullscreen --fps 60 --detail high` |
| Try full 2560×720 anyway | `python3 christmas26_screensaver.py --fullscreen --fps 30 --detail low` |

`--render-scale 0.5` renders 1280×360 and scales it up to the panel. If it
still drops frames, switch off layers one at a time:

```bash
python3 christmas26_screensaver.py --fullscreen --fps 30 --detail low --render-scale 0.5 --no-reflections --no-near-snow
```

These profiles have been measured on a Windows PC only. Check the real
frame rate on your Pi with the benchmark mode, which prints the average FPS:

```bash
python3 christmas26_screensaver.py --fullscreen --fps 0 --frames 300
```

### 4. Start automatically (systemd)

`systemd/christmas26.service` starts the screensaver after the graphical
session. It assumes:

- the folder lives at `/home/pi/HX-C149HAX01.1-14.5-Screensavers/christmas26`
  with a `.venv` inside;
- the desktop user is `pi` with user id 1000 (`id -u`);
- the Wayland socket is `wayland-0` (`echo $WAYLAND_DISPLAY` in a desktop terminal).

Edit the file if yours differ, then:

```bash
sudo cp systemd/christmas26.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now christmas26.service
```

Check it with `systemctl status christmas26.service` and
`journalctl -u christmas26.service -e`. To stop it and switch it off:

```bash
sudo systemctl disable --now christmas26.service
```

### 5. Update

```bash
cd ~/HX-C149HAX01.1-14.5-Screensavers/christmas26
git pull
sudo systemctl restart christmas26.service   # only if the service is installed
```

## Windows development

Install [Python 3.12](https://www.python.org/downloads/windows/) and
[Git for Windows](https://git-scm.com/download/win). Open Windows Terminal
(**Win+X**, then **I**) and run:

```powershell
git clone https://github.com/CustomDeedsAustralia/christmas26-screensaver.git
cd christmas26-screensaver
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py -3.12 christmas26_screensaver.py --dev --fps 60 --detail high
```

`--dev` opens a resizable 1280×360 preview (`--scale 0.5`). The scene is
still rendered at 2560×720.

| Key | Action |
|-----|--------|
| **Esc** or **Q** | Quit |
| **S** | Send Santa across now |

To see the timed events quickly while tuning:

```powershell
py -3.12 christmas26_screensaver.py --dev --santa-interval 5 10 --train-interval 8
```

## Time of day

![The same scene at midday, dusk, evening and the small hours](docs/christmas26-day-cycle.png)

| System clock | Scene |
|--------------|-------|
| 09:00 - 15:00 | Pale winter daylight; city windows dark, lights faint |
| 15:00 - 18:20 | Amber dusk turning purple; windows switch on one by one |
| 18:20 - 24:00 | Dark purple deepening to midnight black; windows go dark one by one |
| 00:00 - 05:30 | Black sky, a handful of night owls, the room lamp turned down |
| 05:30 - 09:00 | Dawn; early risers switch on, then daylight returns |

To see another time of day, or to watch a whole day pass quickly:

```powershell
py -3.12 christmas26_screensaver.py --dev --clock 21:30 --clock-speed 0
py -3.12 christmas26_screensaver.py --dev --clock 15:00 --clock-speed 600
```

`--clock-speed 0` freezes the time; `600` runs a full day in 2.4 minutes.
On the Pi, use `python3` in place of `py -3.12`.

## Santa

| Option | Default | Meaning |
|--------|---------|---------|
| `--no-santa` | on | Switch the flyby off |
| `--santa-interval MIN MAX` | `30 300` | Seconds between flybys, picked at random in this range |
| `--santa-speed` | `170` | Pixels per second (about 17 seconds to cross) |
| `--santa-size` | `1.0` | Size multiplier, 0.3 to 3.0 (1.0 is about 420 px long) |

The same defaults are constants at the top of `christmas26_screensaver.py`:
`SANTA_ENABLED`, `SANTA_INTERVAL`, `SANTA_SPEED`, `SANTA_SIZE` and
`SANTA_ALTITUDE` (the height band he flies in).

## Useful options

- `--fps 30` - frame cap (60 on a Pi 5 or a PC; 0 for no cap)
- `--detail low|medium|high` - snow layers, flakes, bulbs, reflections, city tree lights
- `--render-scale 0.5` - internal render resolution (Pi speed-up)
- `--speed 1.0` - animation speed multiplier
- `--clock HH:MM` - start at this time of day instead of the system clock
- `--clock-speed 1` - scene clock multiplier (0 freezes the time of day)
- `--train-interval 30` - seconds between monorail departures
- `--no-train` / `--no-santa` - disable the monorail or Santa
- `--no-far-snow` / `--no-near-snow` / `--no-reflections` / `--no-steam` - disable individual layers
- `--seed 42` - repeatable city layout
- `--frames 300` - benchmark mode (prints average FPS)
- `--screenshot out.png` - save the final frame (use with `--frames`)

Run `python3 christmas26_screensaver.py --help` for the complete list.

## Optional artwork overrides

The screensaver is fully procedural, but you may drop files into an `assets`
folder beside `christmas26_screensaver.py` to replace specific pieces. Paths
are resolved relative to the script, never the working directory, and a
missing or unreadable file falls back to the procedural version.

| File | Replaces |
|------|----------|
| `assets/cat.png` | The cat (drawn at 260×140; use transparency; the whole image breathes) |
| `assets/santa.png` | Santa and the reindeer, facing right (scaled to 425 px wide at size 1.0; no leg animation) |

## Tuning constants

Scene placement, palette and timing live near the top of
`christmas26_screensaver.py`:

- `WALL_W`, `FLOOR_Y`, `RAIL_Y`, `CHAIR_X`, `TABLE_X`, `MINI_TREE_X`,
  `CITY_TREE_X`, `TRACK_Y` - where things sit
- `SKY_KEYS` - sky, ambient light and night level for each hour of the day
- `INTERIOR_KEYS` - how bright the lamp behind the doors is through the day
- `SANTA_*`, `TRAIN_INTERVAL`, `TRAIN_SPEED`, `CAT_BREATH_SECONDS`,
  `CAT_BREATH_AMOUNT`, `CAT_TWITCH_INTERVAL`
- `DETAIL_PRESETS` and `SNOW_LAYERS` - per-preset counts and snow speeds
- `BULB_COLORS`, `TREE_LIGHT_COLORS`, `WINDOW_WARM` - light colours

## Troubleshooting

See [docs/BUG_SOLUTIONS.md](docs/BUG_SOLUTIONS.md).

## License

[MIT](LICENSE). Copyright (c) 2026 CustomDeedsAustralia.
