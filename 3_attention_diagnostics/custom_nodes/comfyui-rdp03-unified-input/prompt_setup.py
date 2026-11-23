"""Prepare two-person RDP03 queries without changing the generation prompt.

This module uses only the Python standard library.  It does not encode text,
interpret regional geometry, load ComfyUI, or change the RDP03 observer.
"""

from __future__ import annotations

import re
from typing import NamedTuple


SCHEMA_VERSION = "rdp03-unified-input/1.0"
MODES = ("BASELINE", "COUPLE", "MASK", "AREA")
SUPPORTED_PARTS = (
    "hair", "eyes", "eye", "scarf", "sweater", "shirt", "skirt",
    "dress", "coat", "jacket", "pants", "trousers", "shorts",
    "hat", "ribbon", "gloves", "boots", "shoes",
)
_PART = re.compile(r"\b(" + "|".join(SUPPORTED_PARTS) + r")\b", re.I)
_STATIC_WEIGHT = re.compile(r":\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)\s*$")
_FUNCTION = re.compile(r"\b(COUPLE|MASK|AREA)\s*\(", re.I)
_UPPER_FUNCTION = re.compile(r"\b([A-Z][A-Z_0-9]*)\s*\(")
_PERSON_MARKER = re.compile(
    r"(?:girl|boy|person|character|subject)\s*(?:[A-Z]|\d+)", re.I
)
_COUNT = re.compile(
    r"\b(\d+)\s*(girls?|boys?|people|persons?|characters?|subjects?)\b",
    re.I,
)
_WORD_COUNT = re.compile(
    r"\b(?:three|four|five|six|seven|eight|nine|ten|multiple|many)"
    r"\s+(?:girls?|boys?|people|persons?|characters?|subjects?)\b",
    re.I,
)
_GENERIC_BACKGROUND = {
    "simple", "plain", "clean", "solid", "flat", "minimal", "minimalist",
    "empty", "blurred", "blurry", "detailed",
}
_NON_COLOR_ONLY = {
    "long", "short", "medium", "straight", "curly", "wavy", "braided",
    "messy", "shiny", "silky", "flowing", "tied", "loose", "large",
    "small", "big", "wide", "narrow", "beautiful", "bright", "dark",
    "light", "open", "closed",
}
_POSITION_CLAUSE = re.compile(
    r"(?:(?:standing|sitting|positioned|located)\s+)?"
    r"(?:on\s+the\s+)?(?:left|right)(?:\s+side)?", re.I
)
_FORMAT_HELP = (
    "Supported format: two people in two explicit parenthesized groups "
    "(named characters are allowed), or two explicit girlA/girlB-style "
    "markers; alternatively exactly two COUPLE(...) clauses, or "
    "GLOBAL AND person-X MASK/AREA(...) AND person-Y MASK/AREA(...). "
    "Use comma-separated attribute phrases such as 'red hair' or "
    "'dark blue shirt'."
)


class PromptSetupError(ValueError):
    """An input cannot be resolved safely under the two-person contract."""


class _Segment(NamedTuple):
    text: str
    start: int
    end: int


def _fail(message: str) -> None:
    raise PromptSetupError(f"{message} {_FORMAT_HELP}")


def _matching_close(text: str, opening: int) -> int:
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    _fail("Unbalanced parentheses.")


def _split_top_level(text: str) -> list[_Segment]:
    """Split commas while preserving source slices and nested prompt weights."""
    parts = []
    depth = 0
    start = 0
    for index, character in enumerate(text):
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth < 0:
                _fail("Unbalanced parentheses.")
        elif character == "," and depth == 0:
            parts.append(_Segment(text[start:index], start, index))
            start = index + 1
    if depth:
        _fail("Unbalanced parentheses.")
    parts.append(_Segment(text[start:], start, len(text)))
    return parts


def _unwrap(text: str) -> str:
    """Remove enclosing static weight syntax only in the analysis copy."""
    value = text.strip().strip(",").strip()
    while value.startswith("(") and _matching_close(value, 0) == len(value) - 1:
        value = value[1:-1].strip()
        # A weight on the entire enclosing expression is not generation text.
        value = _STATIC_WEIGHT.sub("", value).strip()
    return value


def _normal(text: str) -> str:
    return " ".join(text.casefold().split())


def _occurrences(text: str, phrase: str) -> int:
    # This is a lexical precheck; original RDP03 still validates actual tokens.
    pattern = r"(?<!\w)" + re.escape(_normal(phrase)) + r"(?!\w)"
    return len(re.findall(pattern, _normal(text)))


def _function_spans(text: str) -> list[tuple[str, int, int]]:
    found = []
    for match in _FUNCTION.finditer(text):
        name = match.group(1)
        if name not in MODES or text[match.start():match.end()] != name + "(":
            _fail("Regional functions must use uppercase COUPLE(, MASK( or AREA(.")
        opening = match.end() - 1
        found.append((name, match.start(), _matching_close(text, opening) + 1))
    return found


def _without_geometry(text: str) -> str:
    value = text
    for _, start, end in reversed(_function_spans(text)):
        value = value[:start] + value[end:]
    return value


def _attribute_queries(branch: str, label: str) -> list[str]:
    body = _unwrap(_without_geometry(branch))
    queries = []
    used_parts = set()
    for segment_index, segment in enumerate(_split_top_level(body)):
        phrase = _unwrap(segment.text)
        if not phrase:
            continue
        matches = list(_PART.finditer(phrase))
        if not matches:
            raw = segment.text.strip()
            # Known examples declare identity in the first weighted/name
            # clause.  This is a text label, not inferred image identity.
            identity = segment_index == 0 and (
                _PERSON_MARKER.fullmatch(phrase)
                or (
                    raw.startswith("(")
                    and _matching_close(raw, 0) == len(raw) - 1
                    and bool(_STATIC_WEIGHT.search(raw[1:-1]))
                )
            )
            if identity or _POSITION_CLAUSE.fullmatch(phrase):
                continue
            _fail(
                f"{label}: cannot resolve clause {phrase!r} as a declared "
                "person label, position, or supported attribute. "
                "Unknown attribute clauses are not silently omitted."
            )
        if len(matches) != 1 or matches[0].end() != len(phrase):
            _fail(
                f"{label}: attribute clause {phrase!r} is ambiguous. "
                "Put each specified color/appearance + body part or garment "
                "in its own comma-separated clause."
            )
        match = matches[0]
        descriptor = phrase[:match.start()].strip()
        if not descriptor:
            _fail(f"{label}: {phrase!r} has no specified color/appearance.")
        words = set(re.findall(r"[A-Za-z]+", descriptor.casefold()))
        if words and words <= _NON_COLOR_ONLY:
            _fail(f"{label}: {phrase!r} does not specify a color/appearance query.")
        if any(mark in descriptor for mark in "()/:;"):
            _fail(f"{label}: use a complete, plainly written attribute phrase.")
        part = match.group(1).casefold()
        part = "eyes" if part == "eye" else part
        if part in used_parts:
            _fail(f"{label}: more than one query describes {part!r}; clarify it.")
        used_parts.add(part)
        queries.append(phrase)
    if not queries:
        _fail(f"{label}: no unambiguous supported attribute phrase was found.")
    if len(queries) > 16:
        _fail(f"{label}: original RDP03 accepts at most 16 query phrases per group.")
    return queries


def _baseline_branches(text: str) -> tuple[dict[str, str], str]:
    pieces = _split_top_level(text)
    groups = []
    for piece in pieces:
        value = piece.text.strip()
        if (
            value.startswith("(")
            and _matching_close(value, 0) == len(value) - 1
            and _PART.search(value)
        ):
            groups.append(piece)
    if len(groups) > 2:
        _fail("More than two person groups are present.")
    if len(groups) == 2:
        first, second = groups
        if text[first.end:second.start].strip(" ,\t\r\n"):
            _fail("Text between the two person groups has no clear owner.")
        if text[second.end:].strip(" ,\t\r\n"):
            _fail("Place shared scene text before both person groups.")
        return {
            "GLOBAL": text[:first.start],
            "X": first.text,
            "Y": second.text,
        }, "two_parenthesized_person_groups"
    if groups:
        _fail("Only one explicit person group was found.")

    markers = [
        piece for piece in pieces
        if _PERSON_MARKER.fullmatch(_unwrap(piece.text))
    ]
    if len(markers) != 2:
        _fail("Baseline needs exactly two explicit person groups or markers.")
    first, second = markers
    if _normal(_unwrap(first.text)) == _normal(_unwrap(second.text)):
        _fail("The two explicit person markers must be different.")
    return {
        "GLOBAL": text[:first.start],
        "X": text[first.start:second.start],
        "Y": text[second.start:],
    }, "two_explicit_person_markers"


def _global_queries(global_text: str) -> tuple[list[str], str]:
    clauses = [
        _unwrap(p.text) for p in _split_top_level(global_text)
        if _unwrap(p.text)
    ]
    backgrounds = [
        phrase for phrase in clauses
        if re.search(r"\bbackground$", phrase, re.I)
    ]
    specific = [
        phrase for phrase in backgrounds
        if _normal(phrase).removesuffix(" background") not in _GENERIC_BACKGROUND
        and _normal(phrase) != "background"
    ]
    candidates = specific or backgrounds
    if len(candidates) > 1:
        _fail("More than one equally specific global background query is present.")
    if candidates:
        return candidates, "background_clause"
    fallback = [
        phrase for phrase in clauses
        if not _COUNT.fullmatch(phrase) and not _PART.search(phrase)
    ]
    if not fallback:
        _fail("A shared scene/background phrase is required before both people.")
    return [fallback[0]], "first_shared_non_count_scene_clause"


def prepare_prompt(text: str) -> dict:
    """Resolve a supported two-person prompt and preserve positive_text exactly.

    Attribute queries preserve the original clause wording (including colors
    and qualifiers).  No fixed red/blue query set or semantic name guess is
    substituted.  Native Prompt Control remains responsible for geometry.
    """
    if not isinstance(text, str) or not text.strip():
        _fail("Provide a nonempty positive prompt string.")
    if "\x00" in text:
        _fail("NUL characters are unsupported.")
    if re.search(r"[\[\]<>{}|$]|__", text):
        _fail("Dynamic syntax, schedules, LoRAs and prompt macros are unsupported.")
    if re.search(r"\b(?:BREAK|CAT|AVG|AVG_WEIGHT|TE_WEIGHT)\b", text):
        _fail("Prompt concatenation, averaging and tokenizer overrides are unsupported.")
    if _WORD_COUNT.search(text):
        _fail("This template supports exactly two people, not three or more.")
    counts = [int(match.group(1)) for match in _COUNT.finditer(text)]
    if any(count > 2 for count in counts):
        _fail("This template supports exactly two people, not three or more.")
    # Reject an explicit extra gender group, e.g. '2girls, 1boy'.  Identical
    # repeated tags are not counted twice; general counts can be restatements.
    gender_counts = {}
    for match in _COUNT.finditer(text):
        noun = match.group(2).casefold().rstrip("s")
        if noun in ("girl", "boy"):
            gender_counts[noun] = max(gender_counts.get(noun, 0), int(match.group(1)))
    if sum(gender_counts.values()) > 2:
        _fail("The explicit girl/boy counts request more than two people.")
    # Repeated count tags are not added: a repeated '2girls' is not four people.
    _split_top_level(text)
    for match in _UPPER_FUNCTION.finditer(text):
        if match.group(1) not in (*MODES[1:], "AND"):
            _fail(f"Unsupported prompt function: {match.group(1)}.")
    calls = _function_spans(text)
    kinds = {name for name, _, _ in calls}
    if len(kinds) > 1:
        _fail("Mixed regional modes are unsupported in one prompt.")
    mode = next(iter(kinds)) if kinds else "BASELINE"
    if mode == "BASELINE":
        if re.search(r"\bAND\b", text):
            _fail("AND clauses require an explicit uniform MASK or AREA mode.")
        branches, strategy = _baseline_branches(text)
    elif mode == "COUPLE":
        if len(calls) != 2 or re.search(r"\bAND\b", text):
            _fail("COUPLE needs exactly two COUPLE(...) clauses and no AND.")
        (_, start1, end1), (_, start2, end2) = calls
        branches = {
            "GLOBAL": text[:start1],
            "X": text[end1:start2],
            "Y": text[end2:],
        }
        strategy = "two_COUPLE_branches"
    else:
        separators = list(re.finditer(r"\bAND\b", text))
        if len(separators) != 2 or len(calls) != 2:
            _fail(f"{mode} requires exactly GLOBAL AND X AND Y and two regions.")
        a, b = separators
        branches = {
            "GLOBAL": text[:a.start()],
            "X": text[a.end():b.start()],
            "Y": text[b.end():],
        }
        if _function_spans(branches["GLOBAL"]):
            _fail("The GLOBAL clause must not contain a regional function.")
        if any(len(_function_spans(branches[key])) != 1 for key in ("X", "Y")):
            _fail(f"Each person clause must contain exactly one {mode}(...) region.")
        strategy = "GLOBAL_AND_X_AND_Y"
    if not branches["GLOBAL"].strip(" ,\t\r\n"):
        _fail("A nonempty shared global clause must precede both people.")
    x_terms = _attribute_queries(branches["X"], "X")
    y_terms = _attribute_queries(branches["Y"], "Y")
    global_terms, global_strategy = _global_queries(branches["GLOBAL"])
    if mode == "BASELINE":
        queries = global_terms + x_terms + y_terms
        if len({_normal(q) for q in queries}) != len(queries):
            _fail(
                "Baseline repeats a query phrase across people/groups. Original "
                "RDP03 requires a unique occurrence in its single text branch; "
                "this template cannot assign identical phrases to people."
            )
        for query in queries:
            if _occurrences(text, query) != 1:
                _fail(
                    f"Baseline query {query!r} is not unique in the full prompt. "
                    "No person identity or token occurrence will be guessed."
                )
    else:
        for name, queries in [
            ("GLOBAL", global_terms), ("X", x_terms), ("Y", y_terms)
        ]:
            for query in queries:
                if _occurrences(branches[name], query) != 1:
                    _fail(f"{name}: query {query!r} is not unique in its branch.")
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": mode,
        "global_terms": global_terms,
        "x_terms": x_terms,
        "y_terms": y_terms,
        "positive_text": text,
        "branch_texts": branches,
        "resolution_report": {
            "person_count": 2,
            "branch_strategy": strategy,
            "global_query_strategy": global_strategy,
            "query_count": len(global_terms) + len(x_terms) + len(y_terms),
            "positive_text_preserved": True,
            "geometry_authority": "native Prompt Control",
            "query_validation": (
                "Lexical precheck only; original RDP03 retains final actual "
                "CLIP-L/G token matching and uniqueness checks."
            ),
        },
    }
