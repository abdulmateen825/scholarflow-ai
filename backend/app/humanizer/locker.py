import re
from dataclasses import dataclass

_PROTECTED = re.compile(
    r"\$\$.+?\$\$|\$[^$\n]+\$|`[^`\n]+`|\[S\d+(?:\s*[,;]\s*S\d+)*\]|\[\d+\](?!\()|\[[^\]\n]+\]\([^)\n]+\)|\\\[[^\]\n]+\\\]|"
    r"\([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+)*,\s*(?:18|19|20)\d{2}[a-z]?\)|\"[^\"\n]+\"|“[^”\n]+”|(?<!\w)\d[\d,]*(?:\.\d+)?\s?%?(?!\w)", re.S)
_TOKEN = re.compile(r"⟦(\d+)⟧")


@dataclass
class LockedText:
    text: str
    originals: list[str]

    def unlock(self, rewritten: str) -> str | None:
        """The rewritten text with the originals back in place, or None if any token was lost, repeated or invented."""
        if sorted(int(number) for number in _TOKEN.findall(rewritten)) != list(range(len(self.originals))):
            return None
        return _TOKEN.sub(lambda match: self.originals[int(match[1])], rewritten)


def lock(text: str) -> LockedText:
    originals: list[str] = []

    def replace(match: re.Match) -> str:
        originals.append(match[0])
        return f"⟦{len(originals) - 1}⟧"

    return LockedText(_PROTECTED.sub(replace, text), originals)
