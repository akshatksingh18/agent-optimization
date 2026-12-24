# iPhone testing trial

Can Claude test the sideloaded apps on Akshat's real iPhone (iOS 27) from the Windows ARM64 laptop?

**Status:** built and running on the laptop; waiting for the iPhone on a cable. Nothing on the phone is proven yet.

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
- Run `iphone-control daemon` for a test and stop it afterwards. With no phone it starts, lists its 18 tools and
  opens no network port.
- The phone needs Trust and Developer Mode. The first connection downloads Apple's signed developer image from a
  public GitHub mirror (`doronz88/DeveloperDiskImage`).
- Quit IPA Installer, Impactor and Sideloadly's daemon during a test (one tool per phone), then start them again.

## Limits

- Whatever Claude views goes to the model provider: open only the app under test, with a Focus on.
- No saved passcode, Wi-Fi control or developer tools (logs, crash reports, installs) in the first run.
- Asking before sending, paying or deleting is only an instruction to the agent, not a block.

## Gate

Connect by cable, then open Music App's Home, Search, Library and player, read each screen and tap reliably.
Register it with Claude Code (`iphone-control mcp-config` prints the command) only after that passes.
