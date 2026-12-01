"""정규식 조합 로직 (J-1). 즐겨찾기 정규식을 '|'(OR)로 이어 붙이거나 제거한다."""
from __future__ import annotations

SEP = "|"


def _parts(text: str) -> list[str]:
    return [p for p in (s.strip() for s in text.split(SEP)) if p]


def _find(parts: list[str], needle: list[str]) -> int:
    n = len(needle)
    for i in range(len(parts) - n + 1):
        if parts[i:i + n] == needle:
            return i
    return -1


def contains(text: str, pattern: str) -> bool:
    needle = _parts(pattern)
    return bool(needle) and _find(_parts(text), needle) >= 0


def add(text: str, pattern: str) -> str:
    """pattern이 조합에 없을 때만 끝에 추가."""
    return SEP.join(_parts(text)) if contains(text, pattern) else toggle(text, pattern)


def toggle(text: str, pattern: str) -> str:
    """pattern이 조합에 있으면 제거, 없으면 끝에 추가. 결과는 '|'로 결합된 문자열."""
    parts, needle = _parts(text), _parts(pattern)
    if not needle:
        return SEP.join(parts)
    idx = _find(parts, needle)
    if idx >= 0:
        del parts[idx:idx + len(needle)]
    else:
        parts.extend(needle)
    return SEP.join(parts)
