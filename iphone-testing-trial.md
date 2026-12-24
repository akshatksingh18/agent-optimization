# iPhone testing trial

Can Claude test the sideloaded apps on Akshat's real iPhone (iOS 27) from the Windows ARM64 laptop?

**Status:** gate passed over USB on iOS 27.2.1, registered with Claude Code as `iphone` (user scope). Playback, typing,
FlowState and long sessions are untested.

## Choice

- **[iphone-control](https://github.com/Derrors/iphone-control) 0.5.4** (MIT, commit `2c2820c`): on iOS 27 it
  installs nothing on the phone and needs no Apple ID, so it uses no free app slot. Windows support is
  experimental, USB only, with no published build, service or self-update.
- **[SideTap](https://github.com/ucsandman/SideTap) not chosen:** needs a signed helper app (one of three free
  slots, renewed every 7 days) and has open setup failures on iOS 27 (its issues 16, 17 and 18).
- Fallback: the published Linux ARM64 package in WSL2, with the USB connection handed over to it.

## Setup

- `.github/workflows/iphone-control-build.yml` builds the reviewed commit (native ARM64, and x64 as backup).
  Review a new upstream commit before changing the pin.
- Everything local is in `~/oss-trials/`: `iphone-control-src/` (reviewed source), `iphone-control-bin/` (build),
  `scripts/iphone_mcp.py` (calls its MCP tools from a shell). Its data is in `~/.local/share/iphone-control`.
- The `iphone` tools work only while `iphone-control daemon` runs: start it for a test, wait for `iphone-control status`
  to say Ready (about 8 seconds, first image download included), and stop it afterwards. It opens no network port.
- The phone needs Trust and Developer Mode. The first connection downloads Apple's signed developer image from a
  public GitHub mirror (`doronz88/DeveloperDiskImage`).
- Quit IPA Installer, Impactor and Sideloadly's daemon during a test (one tool per phone), then start them again.

## Limits

- Whatever Claude views goes to the model provider: open only the app under test, with a Focus on.
- No saved passcode, Wi-Fi control or developer tools (logs, crash reports, installs) in the first run.
- Asking before sending, paying or deleting is only an instruction to the agent, not a block.

## Results

- Worked: open Music App, read and picture Home, Search, Your Library and the full player, tap by name and by position,
  close the player, scroll. Opening the app, reading it and taking a picture took about 5 seconds together.
- Tap by name (`iphone_tap_element`), and look again after anything that can move the screen. A position planned
  before Search opened its keyboard landed on the dictation key and turned the microphone on for a few seconds.
- A picture taken straight after a tap can catch the animation: wait for a named element first.
- Element lists also show items hidden behind the app, so confirm with a picture what is really visible.
