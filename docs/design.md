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

This gives the part of a flap only. A module 0.58 flap early reads as 0.42 late until the flap itself is recognized, so
**offsets must not be saved from this step alone.**

## Recognizing flaps (next)

The app's `flap-sets.json` in split-flap lists what every drum shows, in order. Draw each flap from that list and the artwork,
and ask "is this the flap I expect?" instead of "what does this say?". Use several flaps in a row: one can be misread, but a
sequence fits one place on the drum. Allow for brightness and size. Keep each app's flap list as input, not in the code.

One printed flap carries the top half of flap n and the bottom half of flap n + 1. A blank top at n with a blank bottom at
n + 1 is one bad flap, and the report should say so.

## Saving offsets (after that)

Back up every module's settings, matched by hardware ID. Write the old settings with only `foff` changed, read them back, measure
again. Undo writes the old ones back.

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

- A module adjusts its brake lead after every move, nudges included, and saving any setting saves the lead too. The controller
  needs a nudge that leaves the lead alone, in its web API so that no USB cable is needed.
- Daylight fading made nearly blank flaps look different. Flap matching has to allow for it: fixed contrast limits aren't enough.
- A printed guide that clips round one module's window could give the camera scale and an exact height for the split line.
  Flaps swing about 21 mm out, so nothing may cross the window.
- Colored and blank flaps have little to match on. Red and orange may look alike in warm light.
- Bigger displays: about five rows at a time, then move the camera.
