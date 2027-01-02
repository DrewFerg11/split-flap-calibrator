# Design

## Goal

Aim a camera at a group of rows, press Start, read a report. No marking corners, no reading flaps by eye, no AI service.
When the result for a module is unclear, say so and leave that module alone.

## Facts it rests on

- 10,856 encoder counts and 52 flaps a turn: about 208.8 counts a flap. The drum only turns forward.
- `foff` moves where a module stops, one value for the whole drum. Raise it if the module stops too early.
- The controller stores module settings, not the module. Saving one setting saves all of that module's settings.

## How a measurement works

1. **Find.** Move modules one at a time. The part of the picture that changes is that module.
2. **Nudge** every module about 20 counts at a time and take a picture after each nudge.
3. **Drops.** A falling flap changes the picture far more than a nudge does. Two drops about one flap apart mark the edges of one
   flap's window, and the middle of the window is the best place to stop.
4. **Repeat** at three places round the drum and average them as angles, since 0.45 early and 0.45 late are next to each other.

This gives the part of a flap only: a module 0.58 flap early reads as 0.42 late. The whole flaps come from recognizing the flaps
in the pictures taken half way between drops, up to nine for each module. **Never save an offset for a module whose flaps weren't
recognized.**

## Recognizing flaps

The app's `flap-sets.json` in split-flap lists what every drum shows, in order. Draw each flap from that list and the artwork,
and ask "is this the flap I expect?" instead of "what does this say?". Several flaps are used together: one can be misread, but
a set of them fits one place on the drum. Each app's flap list is an input, not in the code.

1. **Draw** (`artwork.py`). Text comes from League Gothic at the printed height, squeezed to the printed width. A list doesn't
   say what an icon looks like, so icons and arrows need the outlines the flaps were printed from: a JSON file for each drum
   with `face` and `height` in mm and, for every flap, its `contours`. Without them those flaps are left out.
2. **Line up** (`match.py`). For every drum and every turn of it, slide and scale the drawings over the pictures. All the
   pictures of a module share one position and one scale, which is what makes a wrong turn fit badly.
3. **Even out the light.** Daylight on the display adds about the same brightness to black and to print, and the contrast hardly
   changes. So the level of the enclosure around the flap, which never changes, is taken off each picture.
4. **Score** both halves of each flap, from 0 to 1. The answer counts only if it scores 0.75 and beats the next best by 0.1.
   Otherwise the module is unclear.

A half may be from an earlier print with smaller letters (32.7 mm, now 38 mm); one real drum had both.

One printed flap carries the top half of flap n and the bottom half of flap n + 1. A blank top at n with a blank bottom at
n + 1 is one bad flap, and the report says so.

## Finding faulty flaps

Once a module's place is known, `faults.py` compares each half it photographed with every flap on the drum. A half matches from
0.8 up, unless another flap fits it better by 0.1. Otherwise it is blank, looks like that other flap, or doesn't match. `measure`
sees up to nine flaps of each module.

On pictures of all 52 flaps of the real display it found every fault already known by eye: three bad printed flaps, six flaps in
reverse order, an extra divider on two drums and icons in the wrong order. No printed text was reported wrongly. Over three full
turns in changing daylight, two flaps out of 468 got a different answer on another turn: a blank and an icon.

## Checking every flap

`check` measures first, then turns all modules together through every flap and takes one picture at each. It sends modules by
encoder counts to the middle between two drops, so a module that isn't calibrated yet is still seen away from a falling flap.

- **A second look.** Flaps with a problem are photographed once more, and only what both pictures show is reported.
- **Slips.** The last nine flaps are matched against the whole drum again. If they fit another turn, the drum moved against its
  encoder, and that is reported instead of dozens of wrong flaps.
- **Stops.** A module that ends more than 0.3 flap from where it was sent is reported and not moved again.
- **No artwork.** Such a flap counts as wrong only if both halves look like another flap on the drum. The rest are listed as not checked.

## Saving offsets

`calibrate` measures, saves and measures again (`offsets.py`). Only this command and `undo` can save anything: the board refuses
otherwise, and even then it only takes `foff` and `lead`.

1. **Decide.** A module gets a new offset only if its flaps were recognized and its places round the drum agree within 0.3 flap.
   Within 0.05 flap of the middle, nothing is changed.
2. **Back up.** All settings of all measured modules go to a file, with each module's hardware ID. No file, no saving. The IDs
   are from before the measurement: if another module is at an address by now, nothing is saved.
3. **Save** `foff`, after checking that the same module is still at that address, and read it back. The brake lead from before the
   run is saved with it: nudges change what a module has learned, and the controller stores all settings at once.
4. **Prove.** Measure the changed modules again. An offset that doesn't end within 0.15 flap of the middle is put back. The same
   happens when the camera or the cable fails half way.

`undo` puts the offsets of a backup file back, without moving anything. It finds modules by hardware ID, since addresses can
change, and leaves an offset alone that was changed after `calibrate`.

## USB or network

`board.py` talks to the controller's USB console, `web_board.py` to its web API. Both offer the same few calls, so everything else
doesn't know which one it has, and both only ever save `foff` and `lead`.

The web API answers a command with a job number, and gives the state of the modules as a list that is renewed once a second. So an
"idle" in that list can be from before the last move. Each entry says how long ago the module was heard, and an entry counts only if
that was after the command reached the module.

A question that gets lost on the network is asked again, and a connection that can't be made is tried again for 20 seconds. A command
that was sent isn't repeated when its answer gets lost, since it may have arrived: the run stops instead.

## The web page

`server.py` serves the page and `run.py` does one run at a time in the background. The browser has the camera, so the run asks the
page for a picture, waits for it and carries on; the measuring code sees an ordinary camera.

- **A picture must be from after the move.** The page waits 250 ms and then takes the next new frame.
- **No picture for 15 seconds ends the run.** So do Stop and closing `sfcal serve`. Offsets that weren't proven yet are
  put back first, as in `sfcal calibrate`.
- **The camera must hold still.** The page holds exposure and focus where the browser and camera allow it, and says so when it can't
  hold the exposure. White balance stays automatic: holding the value our webcam reported for it turned the picture blue.
- **Other web sites can't use it.** Requests must name a known host, and commands need a header that only the page itself can send.

## The Docker image

It holds the web page and nothing else, runs as an ordinary user, and gets no devices: Docker Desktop on Windows and macOS can't pass
a webcam into a container. It answers to `localhost` only, unless `compose.yaml` gives it another name with `command:`.
`docker stop` ends a run like Stop does, so `compose.yaml` allows a minute for putting offsets back.

`.dockerignore` lets in only the files the image needs, so pictures and backups can't end up in it.

## Split-Flap-Display

The code for this other display is in `split_flap_display/`. The camera, finding modules, and talking over the network are shared;
measuring isn't, because the modules work differently:

- **No encoder.** A stepper motor turns the drum, and a sensor sees a magnet once a turn. So a position is a number of motor steps
  after the magnet. `/calibration` in its web API gives those positions and turns modules by a number of steps.
- **Every flap has its own place.** On a real display the distance between two drops went from 44 to 71 steps, where 55 is even. One
  offset for each module can't correct that, so the firmware can store a stop for every letter, and that is what gets measured.
- **Motors differ.** Some turn in 2048 steps, others in about 2038. The firmware's own count from magnet to magnet tells.

**One turn, in nudges.** After homing, all drums turn together in nudges of a sixth of a flap, with a picture after each. A nudge in
which a module's picture changes much more than otherwise is one in which a flap fell. That places each drop to within half a nudge,
about 5 steps. The change is the spread of the difference between two pictures, so light that gets brighter all over doesn't count.

**Finding the modules.** Each is turned alone, and what changes in the picture is that module. On a real display something else once
changed at that moment, and nearly the whole picture was taken for the module. All modules are the same size, so one that seems more
than twice as large as usual is looked for again.

**Letters slide.** Before the next flap falls, a letter moves down by about a tenth of its height. On a real display that changed the
picture almost as much as I turning into J, the two most similar neighbors. So two pictures are compared at every small slide, and
the best fit counts. That took the weakest fall of a module from about 1.5 times what nearly all other nudges change (95 of 100) to
between 2.7 and 5.9 times. It has to be 2.

**Which flap is which.** The shapes of the 37 default flaps are included, taken from the print files. The pictures of a turn are
compared with them in the same way as [above](#recognizing-flaps). That gives the place on the drum, also when some flaps are wrong.
When it isn't clearly these flaps, such as with another font, the blank flap tells: a drum has exactly one, and the order of the
letters is fixed. Only the part of the picture that differs between the flaps is looked at then, because the rest can be the frame.
On a real display, the blank flap had less than half of the contrast of the next emptiest one, on all 15 modules.

**Is it the right flap?** A printed flap has the top half of one letter on its front and the bottom half of the next one on its
back. Both halves are compared with those of every default flap. If another one fits better, that is its name. If none fits, the
half that doesn't is named. Looking at whole flaps is needed: the top halves of P and R are nearly the same, and so are the bottom
halves of E and L.

A flap can also be in back to front. Then it shows the print of its other side, upside down, so every default flap is compared that
way too. On a real display, the 8/9 flap was turned round on purpose. It showed a 6 and an 8, and the first version took it for the
5/6 flap.

The limits come from 95 turns of real modules with the right flaps. Every half scored at least 0.83, where 0.75 is needed, and no
other flap came closer than 0.04, where 0.03 is needed. In the pictures of all these turns, each flap was then replaced by each other
one, and by each one back to front: 256,595 wrong flaps, and all got the right name.

It uses the pictures that the turn takes anyway. The extra characters of a drum with 48 flaps have no shapes, so they aren't compared.

**Unclear means no result:** when not all flaps are seen falling, two fall together, no flap is clearly the blank one of another font,
a turn takes far too many or too few steps, or the firmware lost the magnet.

**A second turn.** The first three can also come from a light that changed or a person who walked by. On a real display, two modules
were unclear in one run and clear in the next. So the modules with unclear pictures get one more turn, with the same limits. One that is
unclear twice gets no result.

**A display that moves by itself** would spoil the measurement, for example when it shows a clock. The firmware counts its moves, so
that is noticed and the run stops.

**Saving.** Every letter gets the middle between the drop that shows it and the next one as its stop. Modules that already stop
within 0.15 of a flap from the middle everywhere are left as they are. The old stops are written to a file first.

**Proving it.** After saving, the modules go to every letter, and each picture is compared with the pictures of the same flaps from
the measuring turn. It has to fit its own letter better than the three before and after it. Letters further away don't count, because
O and 0 can be printed the same, and a stop that is off shows a flap close by. One wrong letter, or a run that breaks off, and the
module gets its old stops back.

**Undo** puts back what is in the file, but only on modules that still have the stops that `calibrate` saved.

**On the web page** the server asks the address which display it is, and gives the page a finished verdict for each module. So the
page itself is the same for both, apart from the flap list and two hints.

Before v1.5.1, the display's `/settings` answer also had the Wi-Fi password in it. Only the seven hardware settings that are needed are
kept.

**Tested:** with simulated drums, some of them spaced as measured on a real display, and with the real firmware in its emulator (see
[emulator.md](emulator.md)). On one real display it calibrated 15 modules with 37 flaps from scratch, twice, and later all 16. On
another, it calibrated five of eight modules. The other three couldn't be read and need motor repairs first. Drums with 48 flaps
have only been simulated.

## Tested on recordings

The code has replayed pictures and counts kept from the real display below:

- Before calibration: all nine modules recognized, and the one that was 0.58 flap early reads 0.58, one flap off.
- After it: all nine recognized, within 0.04 flap.
- 603 tries with nine flaps from three places or five in a row, from three recordings: 437 right, 166 unclear, none wrong.
  Unclear means faulty or unprinted flaps, or a run of numbers that two drums share. With nine flaps from three places, only
  the three modules with the most faulty flaps were ever unclear.
- `check` over the three-turn recording, with a new picture for every second look: all nine modules, 52 flaps each. It found the
  faults listed above and reported no printed text wrongly.

## Learned on real hardware

Three rows of one 200 mm and two 33 mm modules, a 1080p webcam at about 2.7 pixels per mm, room light:

- A drop changed the picture by 33 to 86; a nudge by 1 to 14.
- Three measurements of the same spot agreed within 0.08 flap. Different spots on one drum differed by up to 0.23.
- The display was an early prototype. Before: one module 0.58 flap early, showing the wrong flap at 4 of 6 positions. After setting
  offsets: all nine within 0.10 at every spot. The flaps were read by eye for that test.
- Three full turns afterwards: 157 steps, none skipped or doubled, no module off its flap.

Lessons the code is built around:

- Webcam drivers queue old pictures, which put every module one place out. Only use pictures taken after the move.
- A half-received count looked like a finished move. Wait for the text after the number.
- A nudge shorter than a module's learned brake lead (23 to 69 counts) doesn't move it. Go by counts, not nudges sent.

## Open questions

- Older module firmware adjusts the brake lead after every nudge too, and saving any setting saves the lead. `calibrate` puts the
  lead back; `measure` and `check` leave the learned one in the module until its next moves.
- The page ran in Chrome with a simulated board and with a drawn video as the camera. With our webcam only the live picture was
  tried: Chrome on Windows can hold its exposure. Whether 250 ms is enough for its delay is untested.
- The web API was only tested against a stand-in written from the controller's source, not against a controller.
- A printed guide that clips round one module's window could give the camera scale and an exact height for the split line.
  Flaps swing about 21 mm out, so nothing may cross the window.
- Color flaps only count as printed all over. Which color they are isn't checked: red and orange may look alike in warm light.
- Bigger displays: about five rows at a time, then move the camera.
