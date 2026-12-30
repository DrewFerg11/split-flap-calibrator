# Calibrate with an AI agent

An agent types the [commands](command-line.md) for you, asks before the display moves, and explains the results. The measuring is the
same: `sfcal` compares the pictures and decides what is safe to save, not the AI.

**You need:** an AI agent that can run commands on your computer, such as a coding agent, Python 3.11 or newer, and a webcam on the same
computer.

## 1. Get the files

```bash
git clone https://github.com/DrewFerg11/split-flap-calibrator.git
```

Stand the camera on something solid, square to the display, with every module you want to calibrate in view.

## 2. Ask it

Open the folder with your agent and say something like:

> Calibrate my split-flap display. Follow docs/agents.md.

[agents.md](agents.md) has its instructions. It installs `sfcal` and asks you for:

- which of the two displays you have, and its address or USB port
- which camera to use, and which modules are in view
- for split-flap, the app's flap list

It should ask again before it saves anything.

## Good to know

- **Pictures can leave your computer.** If the agent looks at a camera picture, that picture goes to the company behind it. It's told to
  ask you first.
- **Passwords:** if a split-flap controller has an admin password, set `SFCAL_PASSWORD` yourself instead of typing it to the agent.
- **Changed your mind?** `sfcal undo` puts the old settings back.
