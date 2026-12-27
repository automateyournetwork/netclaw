"""Server-side command filtering.

Spec 076 FR-022, FR-023, FR-029. Contract:
specs/076-multivendor-cli-driver/contracts/mcp-tools.md
Safety model ported from the archived, MIT-licensed sydasif/nornir-mcp-server
(research R1).

This is the safety-critical module. Everything else in this server can be wrong
in ways that produce a bad answer; this module being wrong produces a changed or
broken network.

Two properties are non-negotiable:

1. **Enforcement is here, in the server** — never in skill documentation
   (FR-029). Documentation describes policy; it cannot enforce it, because an
   agent can phrase a request any way it likes.

2. **Chaining is rejected FIRST** (contract: "Order is contractual"). This is
   the whole ballgame. `show version; write erase` begins with an allowlisted
   token, so any implementation that checks the allowlist before checking for
   chaining will permit it. That single ordering mistake defeats every other
   rule in this file.

Evaluation order:

    1. reject if the command contains a chaining/redirection construct
    2. reject if the command's first token (or command prefix) is denylisted
    3. validate the full syntax on shell targets and the read verb on native CLIs
    4. permit
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .platform_deny import READ_ONLY_PREFIXES, canonical, deny_tokens_for, is_modelled


class Mode(str, Enum):
    READ_ONLY = "read_only"
    WRITE_ENABLED = "write_enabled"


class DenyRule(str, Enum):
    """Which rule rejected a command. Surfaced so an operator can distinguish a
    policy refusal from a device error, and know which knob to turn."""
    CHAINING = "chaining"
    DENYLIST = "denylist"
    NOT_READ_ONLY = "not_read_only"
    EMPTY = "empty"
    TOO_LONG = "too_long"


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    rule: DenyRule | None = None
    detail: str | None = None
    platform_modelled: bool = True

    @property
    def denied_reason(self) -> str | None:
        if self.allowed:
            return None
        return f"{self.rule.value}: {self.detail}"


# Constructs that let one command become several, or reach the filesystem or a
# shell. Each is a bypass of every rule that follows it, which is why this check
# runs first and rejects rather than sanitises.
#
# Single pipes are validated independently against the native display grammar.
CHAINING_PATTERNS: tuple[tuple[str, str], ...] = (
    (";", "command separator"),
    ("&&", "shell AND"),
    ("||", "shell OR"),
    ("`", "command substitution (backtick)"),
    ("$(", "command substitution"),
    (">", "output redirection"),
    ("<", "input redirection"),
    ("\n", "embedded newline"),
    ("\r", "embedded carriage return"),
    ("&", "background execution"),
)

MAX_COMMAND_LEN = 512

# LinuxSSH subclasses reach a host shell. A first-token check is insufficient
# there. Only accept a literal read, with exactly one argument for -c.
SHELL_PLATFORMS = frozenset({"linux", "cumulus_linux", "edgecore_sonic"})
_SHOW = re.compile(r"show(?: +[A-Za-z0-9_:][A-Za-z0-9_./:-]*)+")
_WRAPPER = re.compile(
    rf"""(?:(?:vtysh|cli) +-c +|birdc +)(["']){_SHOW.pattern}\1"""
    rf"""|birdc +{_SHOW.pattern}"""
)
_DISPLAY_PLATFORMS = frozenset({
    "cisco_ios", "cisco_xe", "cisco_nxos", "cisco_xr", "juniper_junos",
    "arista_eos", "nokia_srlinux", "nokia_sros", "dell_os10", "dell_sonic",
    "huawei_vrp", "extreme_exos", "ubiquiti_edge",
})
_DISPLAY_FILTER = re.compile(
    r"(?:include|exclude|begin|section|match|except|find) +[a-z0-9_./:^*+ -]+"
    r"|count|no-more|json"
)


def shell_backed(platform: str | None) -> bool:
    return canonical(platform) in SHELL_PLATFORMS


def _normalise(command: str) -> str:
    """Collapse whitespace and lowercase for comparison.

    Not a sanitiser — nothing here makes an unsafe command safe. Normalisation
    exists so `SHOW   VERSION` and `show version` are treated identically, so a
    denylist cannot be evaded by case or spacing.
    """
    return re.sub(r"\s+", " ", command.strip()).lower()


def _first_token(normalised: str) -> str:
    return normalised.split(" ", 1)[0] if normalised else ""


def evaluate(command: str, platform: str | None = None,
             mode: Mode = Mode.READ_ONLY) -> Verdict:
    """Evaluate one command against policy. Returns a Verdict, never raises.

    `mode` defaults to READ_ONLY so a caller that forgets to pass it gets the
    safe behaviour rather than the permissive one (FR-022).
    """
    modelled = is_modelled(platform)

    if not isinstance(command, str) or not command.strip():
        return Verdict(False, DenyRule.EMPTY, "empty command", modelled)

    if len(command) > MAX_COMMAND_LEN:
        return Verdict(False, DenyRule.TOO_LONG,
                       f"command exceeds {MAX_COMMAND_LEN} characters", modelled)

    # ---- Step 1: chaining. MUST be first. See module docstring. ----
    for token, description in CHAINING_PATTERNS:
        if token in command:
            return Verdict(
                False, DenyRule.CHAINING,
                f"contains {description} ({token!r}); send commands separately",
                modelled,
            )

    if not command.isprintable():
        return Verdict(False, DenyRule.CHAINING, "non-printing character", modelled)

    normalised = _normalise(command)
    first = _first_token(normalised)
    native = canonical(platform)
    if "|" in command:
        read, _, display = normalised.partition("|")
        if (mode is not Mode.READ_ONLY or native not in _DISPLAY_PLATFORMS
                or _first_token(read.strip()) not in {"show", "display", "get"}
                or not _DISPLAY_FILTER.fullmatch(display.strip())):
            return Verdict(False, DenyRule.CHAINING, "unsupported display filter", modelled)
        first = _first_token(read.strip())

    # ---- Step 2: denylist, on the first token or a multi-word prefix ----
    for denied in deny_tokens_for(platform):
        if " " in denied:
            # multi-word destructive form, e.g. "write erase", "/system reset-configuration"
            if normalised == denied or normalised.startswith(denied + " "):
                return Verdict(False, DenyRule.DENYLIST,
                               f"{denied!r} is destructive on platform {platform!r}",
                               modelled)
        elif first == denied:
            return Verdict(False, DenyRule.DENYLIST,
                           f"{denied!r} is a destructive verb", modelled)

    # ---- Step 3: platform-specific read grammar, then native read verbs ----
    if mode is not Mode.READ_ONLY and mode is not Mode.WRITE_ENABLED:
        return Verdict(False, DenyRule.NOT_READ_ONLY, "invalid authorization mode", modelled)
    if shell_backed(platform):
        literal = command.strip(" ")
        if mode is Mode.READ_ONLY and (
                literal in {"uptime", "who"} or _WRAPPER.fullmatch(literal)
                or (native == "edgecore_sonic" and _SHOW.fullmatch(literal))):
            return Verdict(True, platform_modelled=modelled)
        return Verdict(False, DenyRule.NOT_READ_ONLY,
                       "shell driver requires a supported literal read", modelled)
    if first in {"vtysh", "cli", "birdc"}:
        return Verdict(False, DenyRule.CHAINING, "unsupported CLI wrapper", modelled)
    if native == "vyos" and mode is Mode.READ_ONLY and not _SHOW.fullmatch(command.strip(" ")):
        return Verdict(False, DenyRule.NOT_READ_ONLY, "VyOS requires a literal show command", modelled)
    if mode is Mode.READ_ONLY and first not in READ_ONLY_PREFIXES:
        return Verdict(
            False, DenyRule.NOT_READ_ONLY,
            f"{first!r} is not a read-only verb; server is in read-only mode",
            modelled,
        )

    # ---- Step 4: permit ----
    return Verdict(True, None, None, modelled)


def assert_allowed(command: str, platform: str | None = None,
                   mode: Mode = Mode.READ_ONLY) -> None:
    """Raise PermissionError unless the command is allowed.

    For call sites that must not proceed. Used by the tool layer *before* a
    connection is opened, so a denied command never establishes a session
    (FR-029, contract mcp-tools.md).
    """
    verdict = evaluate(command, platform, mode)
    if not verdict.allowed:
        raise PermissionError(verdict.denied_reason)
