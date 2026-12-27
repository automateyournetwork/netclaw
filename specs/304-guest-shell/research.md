# Research

Tested on 2026-12-23 on a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01.

| Finding | Decision |
|---|---|
| `guestshell run` returned nothing for commands with quoted words, and refused lines of 400 characters or more | Open one shell session, send the script as base64 and check its SHA-256 before running it |
| Unicon can enter Guest Shell, but by default it also configures IOx | Always turn that off, and check first that Guest Shell runs |
| `guestshell enable` failed until an interface was configured under `app-hosting appid guestshell` | Explain it in the skill. Enabling stays a separate change |
| Turning on IOx started an unrelated app that held all the CPU for apps | Name other apps and never stop them |
| `timeout` stops a script, and kills one that ignores the first signal | Report exit status 124 and 137 as `stopped` |
| Guest Shell has Python 3.6.8, and printing `ü` failed | Set `PYTHONIOENCODING=utf-8` |
| Python's `.format()` contains a word that the configuration tools refuse | Use a narrower check for scripts, and say that it is not a sandbox |
| Guest Shell already held other people's scripts | Use a new temporary directory, and never touch other files |
