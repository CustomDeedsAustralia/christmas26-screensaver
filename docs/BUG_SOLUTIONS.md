# Bug Solutions

Check this file before fixing a bug in the Christmas 2026 screensaver.

## Wayland-scaled display shows a borderless window

**Symptom:** The 2560×720 borderless window does not fill the panel, or the
desktop panel stays visible.

**Cause:** Compositor scaling changes the logical desktop size, while a
non-fullscreen pygame window still asks for exactly 2560×720 logical pixels.

**Solution:** Run the screensaver with `--fullscreen`:

```bash
python3 christmas26_screensaver.py --fullscreen
```

Do not use `--render-scale` to fix window sizing. That option changes the
internal rendering resolution for performance, not the output window size.

## Raspberry Pi performance

On the tested Pi 4, start with the half-resolution profile below. It is not
just a performance fallback; it also avoids a full-resolution pygame / SDL
surface-lock path seen on that hardware:

```bash
python3 christmas26_screensaver.py --fullscreen --fps 30 --detail low --render-scale 0.5
```

Then remove layers one at a time: `--no-reflections`, `--no-near-snow`,
`--no-far-snow`, `--no-steam`. Measure each change with
`--fps 0 --frames 300`, which prints the average FPS.

The largest fixed cost is the 2560×720 background blit plus the display
flip; only `--render-scale` reduces it.

## Service starts but nothing appears

**Symptom:** `systemctl status christmas26.service` shows restarts, and the
journal has `No available video device` or the DISPLAY / WAYLAND_DISPLAY
warning.

**Cause:** A system service does not inherit the desktop session's
environment, so SDL cannot find the Wayland compositor.

**Solution:** `systemd/christmas26.service` sets `User=pi`,
`XDG_RUNTIME_DIR=/run/user/1000` and `WAYLAND_DISPLAY=wayland-0`. In a
terminal on the Pi desktop, run `whoami`, `id -u` and `echo $WAYLAND_DISPLAY`
and make the three lines match. Then:

```bash
sudo systemctl daemon-reload
sudo systemctl restart christmas26.service
journalctl -u christmas26.service -e
```

## Brief stutter at dusk and dawn

**Symptom:** A few slow frames every minute or so while the sky is changing.

**Cause:** When the clock moves the lighting far enough, every baked layer
is re-lit. `_relight_steps` spreads that work over about 15 frames and swaps
the result in at the end, but each step still costs more than a normal frame
on slow hardware.

**Solution:** Expected. Raise `RELIGHT_THRESHOLD` for fewer, larger steps in
the lighting, or use `--render-scale 0.5`, which makes a re-light about five
times cheaper. Nothing is re-lit while the lighting is steady (most of the
night and the middle of the day).

## Re-lighting is very slow

**Symptom:** After a code change, each re-light takes many times longer.

**Cause:** `Surface.fill(colour, special_flags=BLEND_RGB_MULT)` over a
full-width layer is about 25 times slower than blitting a solid-colour
surface with the same flag (12 ms against 0.5 ms for 2560×470 on a PC).

**Solution:** Tint layers with `Christmas26._tint`, which blits from the
reusable `_solid` surface. Keep blend-flag fills for small sprites only.

## Santa or the monorail is drawn across the wall and the balcony

**Cause:** Both enter from outside the frame, and the wall and floor are part
of the baked background, so nothing covers them again.

**Solution:** `draw()` sets `snow_clip` (the open-air view: right of the wall,
above the floor) before Santa, the city tree lights, the monorail and the far
snow, and clears it afterwards. Draw anything new that belongs out in the
city inside that block.

## A lit window appears on top of a nearer roof, or the railing glass loses a patch

**Cause:** Window lights are painted straight into the baked layers when
they switch. A window that is partly covered would paint over whatever
covers it.

**Solution:** `visible_windows` keeps only windows whose nine sample points
are still the untouched glass colour after the whole layer is drawn, and,
for the far layer, are not covered by the near layer. `_paint_window` puts
the railing glass back over any window that sits behind it. Keep both when
adding scenery, and keep the glass colours (`FAR_BACK_GLASS`, `FAR_GLASS`,
`NEAR_GLASS`) unique, because they are the markers the check looks for.

## Translucent detail punches holes in a sprite

**Symptom:** Shading, folds or highlights drawn with an alpha colour leave
see-through areas.

**Cause:** `pygame.draw.*` and `Surface.fill` write raw RGBA on SRCALPHA
surfaces, replacing the pixel alpha instead of blending.

**Solution:** Draw translucent detail on a separate `Canvas.layer()` and
`paste` it. The only deliberate erase is the hole in the mug handle.

## Dark fringe around sprites

**Cause:** Sprites are drawn larger and smooth-scaled down. Scaling averages
colour and alpha separately, so edges blend toward the transparent black
around the shape.

**Solution:** `Canvas.finish` runs `bleed_edges` first, which copies the edge
colours into the surrounding transparent pixels. Keep it if you add another
way of producing sprites.

## The same seed gives a different city at another detail level

**Cause:** Detail-dependent random draws (number of tree lights, flakes,
bulbs) shifted the shared random sequence.

**Solution:** The far city, near city and balcony each use their own
`random.Random(seed ^ constant)`. Give any new scenery builder its own
stream rather than `self.rng`.

## Far snow costs too much, or flakes cross the chair

**Cause:** Hundreds of per-flake fills in Python, or flakes drawn after the
furniture.

**Solution:** Each far layer is one colour-keyed tile with `RLEACCEL`,
scrolled and wrapped (about 25 times cheaper than per-flake fills). The
furniture and the handrail are drawn after the far snow and before the soft
near flakes. Keep that order in `draw()`.

## Glow pulsing is slow

**Cause:** `set_alpha` on a per-pixel-alpha sprite forces a slow blit path
(about 8 times slower than an additive blit).

**Solution:** Every pulsing glow is cached at `LEVELS` brightness steps
(`glow_levels`) and blitted with `BLEND_RGB_ADD`. `set_alpha` is used only
for the few steam wisps.

## The scene shows the wrong time of day

**Cause:** The scene follows the system clock, so a Pi with the wrong time
zone or no network time shows the wrong sky.

**Solution:** Set the time zone with `sudo raspi-config` (Localisation
Options). To test a time without changing the clock:

```bash
python3 christmas26_screensaver.py --dev --clock 21:30 --clock-speed 0
```

## Santa never appears

**Cause:** The default gap is random between 30 and 300 seconds, so the
first flyby can be five minutes away. `--no-santa` or `SANTA_ENABLED = False`
switches him off entirely.

**Solution:** Press **S** to send him now, or shorten the gap:

```powershell
py -3.12 christmas26_screensaver.py --dev --santa-interval 5 10
```

## Slow startup

**Symptom:** A pause of a few seconds before the first frame on a Pi.

**Cause:** The city, the furniture, the breathing frames and every glow
level are drawn once at startup so each frame stays cheap.

**Solution:** Expected. `--render-scale 0.5` and `--detail low` shorten it.

## Optional artwork is ignored

**Cause:** Override files must sit in `assets/` beside
`christmas26_screensaver.py` (paths are resolved from `__file__`, not the
working directory) and be named exactly `cat.png` or `santa.png`. An
unreadable file prints a warning on stderr and the procedural version is
used.
