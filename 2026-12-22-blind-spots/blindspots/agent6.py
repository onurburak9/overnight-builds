"""Version 6: version 5 plus a guess. When the email's first half sounds like the caller's own name, or its second half like a
well-known provider, take the name's or the provider's spelling. It is still read back letter by letter."""
from __future__ import annotations

from difflib import SequenceMatcher, get_close_matches

from .agent5 import LINK, ClinicAgentV5

PROVIDERS = ["gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com", "aol.com", "comcast.net", "verizon.net"]
ALIKE = 0.7


def like_name(email: str, name: str) -> str:
    local, _, domain = email.partition("@")
    first, last = name.lower().split()[0], "".join(name.lower().split()[1:])
    shapes = [f"{first}{s}{last}" for s in (".", "_", "-", "")] + [f"{last}{s}{first}" for s in (".", "_", "-", "")]
    shapes += [f"{first[0]}{last}", f"{first[0]}.{last}", first, last]
    if local not in shapes:
        best = max(shapes, key=lambda s: SequenceMatcher(None, local, s).ratio())
        if SequenceMatcher(None, local, best).ratio() >= ALIKE:
            local = best
    if domain not in PROVIDERS and (near := get_close_matches(domain, PROVIDERS, 1, 0.75)):
        domain = near[0]
    return f"{local}@{domain}"


class ClinicAgentV6(ClinicAgentV5):
    def next_question(self) -> str:
        if self.b.email and self.b.email != LINK and self.b.name:
            self.b.email = like_name(self.b.email, self.b.name)
        return super().next_question()
