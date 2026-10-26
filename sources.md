# Sources and evidence limits

Public-source check: 2026-10-26. These links are references, not executable setup instructions.

## Inspiration

[Spotify Engineering: Portal by Spotify cut my Claude Code token usage by 90%](https://engineering.atspotify.com/2026/9/portal-by-spotify-cut-my-claude-code-token-usage-by-90)
describes routing bulk reading and boilerplate to Gemini Flash through Portal/AiKA. It also
reports latency and cases requiring primary-agent reasoning. This is the author's demonstration,
not independent evidence of savings for this project or a general guarantee.

[Spotify shunt README](https://github.com/spotify/portal-ai-plugins/blob/main/plugins/shunt/README.md)
reports three bulk-read examples at 82%, 94% and 94%, with a stated mean of about 90%.
Those numbers concern Claude tokens for the delegated operations. They do not establish a 92%
reduction in total cost, all-model tokens, subscription usage or complete coding sessions.
The implementation depends on Portal/AiKA; the proposed project here does not.

## Implementation caution

[Spotify issue #10](https://github.com/spotify/portal-ai-plugins/issues/10) contains reports
of hook-schema errors and bypass cases. Later comments distinguish a working legacy block path
from invalid allow-path output on particular versions. Treat these as version-specific issue
reports, not proof that every installation fails or that a proposed patch is safe. Recheck current
official client contracts and exact source before implementing hooks.

## Attribution boundary

This repository records an independently written plan inspired by a public routing pattern.
It is unaffiliated with Spotify and copies no upstream code. If source is incorporated later,
review that source's actual license and preserve required notices. No benchmark replication,
installed functionality or product endorsement is implied.
