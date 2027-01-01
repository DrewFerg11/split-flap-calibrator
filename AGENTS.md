# Working rules for agents

Companion to [split-flap](https://github.com/DrewFerg11/split-flap). Read [docs/design.md](docs/design.md) first.

**Asked to calibrate or check a display, not to change this code?** Follow [docs/agents.md](docs/agents.md) instead.

- **Explain the design on its own terms.** Say what it does and why, backed by our own measurements and tests.
- **Give credit in [LICENSE.md](LICENSE.md).** If something builds on another project's work, add it there with a link, and
  check that its license allows the use. Ask people before quoting or naming them from a chat.
- **Protect people's privacy.** Camera pictures can show the room, and controller backups include the Wi-Fi name, so both stay
  out of git: `runs/`, `backup/` and image files are ignored; never use `git add -f`. Test data is numbers or drawn pictures.
  Only `docs/images/` holds pictures. One that shows a room needs its owner's OK first.
  `tests/film_page.py` makes all but `display.webp`, which shows a real display.
- **Measuring never saves a setting.** Moves go through the allow-list in `board.py`. Code that writes settings must
  save the old ones first, be able to put them back, and leave a module alone when the result is unclear.
- **One pull request per change**, titled with Conventional Commits (`feat: ...`, `fix: ...`, `docs: ...`). Never merge, tag
  or release: stop at ready to merge.
- **Before a PR is ready:** `ruff check .` and `pytest` pass. Say what was tested on a real board and what was only simulated.
