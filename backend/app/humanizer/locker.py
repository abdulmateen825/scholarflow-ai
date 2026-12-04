import re
from dataclasses import dataclass

_PROTECTED = re.compile(
    r"\[[0-9]+\]|\([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+)*,\s*(?:18|19|20)\d{2}[a-z]?\)|"
    r"\"[^\"\n]+\"|'[^'\n]+'|“[^”\n]+”|‘[^’\n]+’|"
    r"(?<!\w)\d[\d,]*(?:\.\d+)?\s?%?(?!\w)"
)

@dataclass
class LockedText:
    text: str
    tokens: dict[str, str]
    citations: int

    def unlock(self, rewritten: str) -> tuple[str, bool]:
        restored = rewritten
        intact = True
        for placeholder, original in self.tokens.items():
            if restored.count(placeholder) != 1:
                intact = False
            restored = restored.replace(placeholder, original)
        if "__LOCK_" in restored:
            intact = False
        return restored, intact

class TokenLocker:
    def lock(self, text: str, technical_terms: list[str] | None = None) -> LockedText:
        terms = sorted({term.strip() for term in (technical_terms or []) if term.strip()}, key=len, reverse=True)
        patterns = [_PROTECTED.pattern]
        if terms:
            patterns.append("|".join(re.escape(term) for term in terms))
        matcher = re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.IGNORECASE)
        tokens: dict[str, str] = {}
        citations = 0

        def replace(match: re.Match) -> str:
            nonlocal citations
            original = match.group(0)
            if re.fullmatch(r"\[\d+\]|\([A-Z].*,\s*(?:18|19|20)\d{2}[a-z]?\)", original): citations += 1
            placeholder = f"__LOCK_{len(tokens)}__"
            tokens[placeholder] = original
            return placeholder

        return LockedText(matcher.sub(replace, text), tokens, citations)
