#!/usr/bin/env python3
"""
A film asserts things about a project. This module is where those assertions
are checked against the project itself.

The problem is specific and it has already happened. The five films serving on
sprezzature.ai say **"127 chart kinds"** on screen. The catalogue they describe
holds 167 entries and has since September. The number is baked into ten
``index.html`` files and into five rendered MP4s, so nothing short of a re-cut
can correct it — and nothing anywhere was watching. A film is the one artefact
in the suite that makes claims about the code while living outside it, which is
exactly why it drifts: prose in a README gets read, a number burned into a
keyframe does not.

So a claim here is not a copywriting note. It is a declared pair — the text on
screen, and the place in the code that decides whether that text is true — and
it is checked in **both directions**:

``verify_all``
    every declared claim still matches what the code says;
``undeclared_numbers``
    every number visible in the composition is a declared claim. Without this
    half, the guard only protects the numbers someone remembered to declare,
    which is the same as protecting the ones that were never going to drift.

Only *visible* text is scanned. Stylesheet lengths, keyframe percentages,
animation offsets and hex colours are numbers too, and counting them would
bury the four or five assertions that matter under several hundred that do not
— a measure nobody can read is a measure nobody runs.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal, get_args

#: How a claim's true value is read out of the code. Each one is deliberately
#: dull: a claim must be checkable by a reader holding the repository, not by
#: running the project.
Method = Literal["json_len", "json_key_len", "regex_count", "line_count", "literal"]

#: Elements whose text content is markup machinery, never something a viewer
#: reads. Their contents are dropped before any number is counted.
#:
#: ``meta`` must never be listed here, and it was until 0.4.5. It is a void
#: element: it opens and never closes, so the counter below went up on every
#: ``<meta charset>`` and came down on nothing. ``</head>`` then left the parser
#: one level short of zero and the whole ``<body>`` was read as machinery. Every
#: real document came back with no visible text, ``scan`` said "0 undeclared
#: number(s)" and exited 0: the check that exists to catch the number nobody
#: declared could only fail on a fragment with no head.
_NON_VISIBLE_TAGS = frozenset({"style", "script", "template", "head", "title"})

#: A run of digits, optionally with thousands separators or a decimal part.
#: Deliberately not anchored to word boundaries on the left: "x127" should
#: still surface, because on screen it reads as a number.
#:
#: The plain space in the separator set is load-bearing, not generosity. The
#: French thousands separator is U+00A0, so this class first listed only
#: that -- and the branch could never fire, because `visible_text` collapses
#: runs of `\s` and Python counts U+00A0 as whitespace, so "1 000" always
#: arrived here already spaced with U+0020. Both forms are listed now, so the
#: rule holds whether a caller passes raw markup or normalised text.
#:
#: One separator between two groups, and a space only in front of a group of
#: exactly three digits, which is the shape of a thousands separator. The class
#: was a greedy run of any separators until 0.4.5, so a slide reading
#: "10, 20, 30" was one number and "Since 2026, 167 charts" came back as the
#: single value 2026167. Neither ``--ignore 2026`` nor a claim of 167 could
#: account for that, so the report was wrong in a way its reader could not fix.
#:
#: A space-grouped number starts with one to three digits, never more. Until
#: 0.5.2 the head was any run of digits, so "Since 2026 167 charts" was still
#: read as the single value 2026167: a year cannot head a thousands group,
#: and nobody types "2026 167" for two million.
#:
#: A leading minus is part of the number when nothing word-like touches it
#: on the left: "-12 points" and the same with U+2212 are minus twelve, the dash in
#: "2020-2026" is a range. Without the sign, a claim of 12 accounted for a
#: drop of twelve on screen.
_NUMBER = re.compile(
    "(?:(?<![\\w.,])[-\u2212])?"
    "(?:\\d{1,3}(?:[ \u00a0\u202f]\\d{3}(?!\\d))+(?:[,.]\\d+)?"
    "|\\d+(?:[,._]\\d+)*)"
)


def _collapsed(text: str) -> str:
    """*text* with every run of whitespace reduced to one space, and trimmed."""
    return re.sub(r"\s+", " ", text).strip()


class _VisibleText(HTMLParser):
    """
    Collect the text a viewer would actually see in a composition.

    A composition is HTML, so the cheap way to find its claims is to read its
    text. The care is all in what to leave out: ``<style>`` carries hundreds of
    numbers and ``<script>`` carries hundreds more, and none of them are
    assertions about the project.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []
        # A counter, not a boolean: nested suppressed elements are legal, and a
        # boolean would re-enable collection at the first inner close tag.
        self._suppressed = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body":
            # HTML lets a document omit ``</head>``. Whatever was still open
            # up there, the body is what a viewer sees.
            self._suppressed = 0
        elif tag in _NON_VISIBLE_TAGS:
            self._suppressed += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _NON_VISIBLE_TAGS and self._suppressed:
            self._suppressed -= 1

    def handle_data(self, data: str) -> None:
        if not self._suppressed:
            self.chunks.append(data)

    @property
    def text(self) -> str:
        """The visible text, runs of whitespace collapsed to single spaces."""
        return _collapsed(" ".join(self.chunks))


@dataclass(frozen=True)
class ClaimSource:
    """
    Where a claim's truth is read from.

    Parameters
    ----------
    path : str
        Path to the deciding file, relative to the root passed to
        :func:`verify`. May reach into a sibling repository
        (``sprezzature-figures/...``), which is how a film about the whole
        suite checks a claim about one brick.
    method : Method
        How to turn that file into the claimed value. ``json_len`` is the
        length of a parsed JSON array; ``json_key_len`` the length of the value
        at ``selector``; ``regex_count`` the number of matches of ``selector``;
        ``line_count`` the number of non-blank lines; ``literal`` asserts
        ``selector`` appears in the file verbatim.
    selector : str
        The key, pattern or string the method needs. Unused by ``json_len``
        and ``line_count``.
    """

    path: str
    method: Method
    selector: str = ""


@dataclass(frozen=True)
class Claim:
    """
    One assertion a film makes, and where it is checked.

    Parameters
    ----------
    text : str
        The assertion as it appears on screen, verbatim. Kept because the
        failure message has to let a reader find the frame to re-cut, and a
        bare number does not.
    value : int or str
        The asserted value. An ``int`` for a count; a ``str`` for a
        ``literal`` claim.
    source : ClaimSource
        The place in the code that decides whether ``value`` is still true.
    """

    text: str
    value: int | str
    source: ClaimSource


@dataclass(frozen=True)
class Verdict:
    """The result of checking one claim. ``ok`` is the only thing CI reads."""

    claim: Claim
    actual: int | str | None
    ok: bool
    detail: str


def _parsed(html: str) -> _VisibleText:
    """Run the visible-text parser over *html* and return it, chunks included."""
    parser = _VisibleText()
    parser.feed(html)
    parser.close()
    return parser


def visible_text(html: str) -> str:
    """
    Extract the text a viewer sees from a composition's HTML.

    Parameters
    ----------
    html : str
        The composition markup.

    Returns
    -------
    str
        Visible text with whitespace collapsed. ``<style>``, ``<script>`` and
        document-head content are excluded.

    Examples
    --------
    >>> visible_text("<style>.a{width:127px}</style><p>167 kinds</p>")
    '167 kinds'
    """
    return _parsed(html).text


def numbers_in(text: str) -> list[str]:
    """
    Every number appearing in *text*, in order, as written.

    Returns the written form rather than an ``int`` because that is what has to
    appear in a failure message: a viewer looking for "1,000" will not find
    "1000".

    Parameters
    ----------
    text : str
        Visible text, normally from :func:`visible_text`.

    Returns
    -------
    list[str]
        The numbers as they appear, duplicates kept.
    """
    return _NUMBER.findall(text)


def _as_int(written: str) -> int | None:
    """
    The whole number *written* stands for, or ``None`` when it is not one.

    Spaces of every width group thousands and never mean anything else. A comma
    or a period groups thousands only when every group after it has exactly
    three digits and one mark is used throughout: "1,000", "1.000" and
    "1,000,000" are counts, "1.5", "3,5" and "0.5.1" are not.

    Until 0.5.2 every mark was simply deleted, so "1.5" on screen parsed as 15,
    "3,5 %" as 35 and the version "0.5.1" as 51, and a claim of 15 or 35
    accounted for a decimal it had nothing to do with. A count is never
    fractional, so a written fraction answers to no count; it is accounted
    for only by appearing, as written, in a claim's text or in ``ignore``.
    """
    body = written
    sign = 1
    if body[:1] in ("-", "\u2212"):
        sign, body = -1, body[1:]
    for space in (" ", "\u00a0", "\u202f"):
        body = body.replace(space, "")
    body = body.replace("_", "")
    marks = {ch for ch in body if ch in ",."}
    if len(marks) > 1:
        return None
    if marks:
        head, *groups = body.split(marks.pop())
        if not head or len(head) > 3 or any(len(g) != 3 for g in groups):
            return None
        body = head + "".join(groups)
    try:
        return sign * int(body)
    except ValueError:
        return None


#: The methods :func:`read_actual` knows, the vocabulary a spec is checked
#: against when it loads.
METHODS: tuple[str, ...] = get_args(Method)

#: The methods that read nothing without a selector.
_NEEDS_SELECTOR = frozenset({"json_key_len", "regex_count", "literal"})

#: Largest claim source read, in bytes. A claim's source is a catalogue, a
#: dispatch table or a reference page, never a dataset; the cap stops a claim
#: pointed at a disk image, or a request to the HTTP surface, from reading
#: gigabytes into memory.
MAX_SOURCE_BYTES = 32 * 1024 * 1024


def _inside(root: Path | str, rel: str) -> Path:
    """
    *rel* resolved under *root*, refused when it names a place outside it.

    A claim's path is relative to the root by contract, and the HTTP surface
    takes both from a request. Until 0.5.2 ``Path(root) / "/etc/passwd"`` was
    ``/etc/passwd``, and ``literal`` claims made the route an oracle for any
    file the server could read. A sibling repository is reached by making the
    root the folder that holds the clones, which is how the suite's own films
    are checked.

    The joined path is resolved before the comparison: until 0.7.0 a symbolic
    link inside the root, pointing out of it, passed the spelling checks and
    reopened the same oracle.

    Raises
    ------
    ValueError
        If *rel* is absolute, climbs out of *root* with ``..``, or resolves
        through a link to a place outside *root*.
    """
    rel_path = Path(rel)
    joined = Path(root) / rel_path
    if (
        rel_path.is_absolute()
        or rel_path.drive
        or ".." in rel_path.parts
        or not joined.resolve().is_relative_to(Path(root).resolve())
    ):
        raise ValueError(f"{rel!r} leaves the root; a claim source is a path inside it")
    return joined


def _read(target: Path) -> str:
    """The text of a claim source, refused past :data:`MAX_SOURCE_BYTES`."""
    size = target.stat().st_size
    if size > MAX_SOURCE_BYTES:
        raise ValueError(
            f"{target} is {size} bytes, over the {MAX_SOURCE_BYTES}-byte cap for a claim source"
        )
    return target.read_text(encoding="utf-8")


def read_actual(source: ClaimSource, root: Path | str) -> int | str:
    """
    Read a claim's true value out of the code.

    Parameters
    ----------
    source : ClaimSource
        What to read and how.
    root : Path or str
        Directory ``source.path`` is relative to.

    Returns
    -------
    int or str
        The count, or for a ``literal`` claim the selector when it was found.

    Raises
    ------
    FileNotFoundError
        If the deciding file is absent. Deliberately not swallowed: a claim
        whose source has moved is unverified, and unverified must not read as
        verified. This is the failure mode that let "127" survive.
    ValueError
        If the method cannot be applied to the file's contents.
    """
    target = _inside(root, source.path)
    if not target.exists():
        raise FileNotFoundError(f"claim source is missing: {target}")
    if source.method not in METHODS:
        raise ValueError(f"unknown method: {source.method!r}")
    if source.method in _NEEDS_SELECTOR and not source.selector:
        # ``"" in body`` is true of every file, so an empty ``literal`` selector
        # verified any claim against anything. The same emptiness gives
        # ``regex_count`` one match per position and ``json_key_len`` a key
        # nobody wrote. Refused for all three, before the file is read.
        raise ValueError(f"{source.path}: {source.method} needs a selector, and it is empty")
    text = _read(target)

    if source.method == "json_len":
        parsed = json.loads(text)
        if not isinstance(parsed, list):
            raise ValueError(f"{source.path}: json_len needs a top-level array")
        return len(parsed)

    if source.method == "json_key_len":
        parsed = json.loads(text)
        if not isinstance(parsed, dict) or source.selector not in parsed:
            raise ValueError(f"{source.path}: no key {source.selector!r}")
        value = parsed[source.selector]
        # A list or a mapping has a length that counts something. A string's
        # length is its characters, so ``{"kinds": "abcd"}`` verified a claim
        # of 4 kinds until 0.5.2.
        if not isinstance(value, (list, dict)):
            raise ValueError(
                f"{source.path}: {source.selector!r} holds a {type(value).__name__}, "
                "not a list or a mapping, so it has no count"
            )
        return len(value)

    if source.method == "regex_count":
        # ``re.MULTILINE``, and it is the whole point of this branch.
        #
        # A selector over a source file is written per line -- ``^    "[a-z-]+":
        # check_`` names one entry of a dispatch table -- and ``re.findall``
        # with no flags makes ``^`` mean *start of the file*. So the pattern
        # matched once or not at all, and the count came back 0.
        #
        # Nothing about that reads as a broken selector. It arrives at
        # :func:`verify` as "the film says 20, the code says 0", which is the
        # sentence a claim produces when it has genuinely gone stale -- so the
        # reader goes and re-cuts a frame that was right. The suite worked
        # around it once by writing a literal newline into the YAML instead of
        # an anchor, which is a workaround living in every caller.
        matches = re.findall(source.selector, text, re.M)
        if not matches:
            # Zero is not a count here. A claim exists because a film asserts
            # a quantity, and no film asserts that a thing occurs no times --
            # so a selector matching nothing is a selector that cannot match,
            # and saying so is worth more than a number that will be read as
            # drift.
            raise ValueError(
                f"{source.path}: the selector {source.selector!r} matches "
                f"nothing. That is a pattern to fix, not a count of zero"
            )
        return len(matches)

    if source.method == "line_count":
        lines = text.splitlines()
        return sum(1 for line in lines if line.strip())

    if source.method == "literal":
        if source.selector not in text:
            raise ValueError(f"{source.path}: does not contain {source.selector!r}")
        return source.selector

    raise ValueError(f"unknown method: {source.method!r}")


def verify(claim: Claim, root: Path | str) -> Verdict:
    """
    Check one claim against the code.

    Parameters
    ----------
    claim : Claim
        The assertion to check.
    root : Path or str
        Directory the claim's source path is relative to.

    Returns
    -------
    Verdict
        ``ok`` is False both when the value differs and when the source could
        not be read at all.
    """
    try:
        actual = read_actual(claim.source, root)
    except (OSError, ValueError, TypeError, re.error) as exc:
        # An unreadable source is a failure, never a skip. A guard that goes
        # quiet when its input moves is the shape of defect this suite keeps
        # finding, so it is refused here explicitly.
        #
        # The whole family, not only a missing file: a path that became a
        # directory (OSError), a selector that does not compile (re.error) and
        # a ``json_key_len`` over a number (TypeError) each used to escape as
        # a traceback from the command line and a 500 from the route, instead
        # of the verdict this function promises.
        return Verdict(claim, None, False, f"could not verify: {exc}")

    # Same type as well as same value. ``True == 1`` and ``1.0 == 1`` in
    # Python, so a YAML ``value: yes`` verified any count of one, and a claim
    # nobody could have meant passed as one that holds.
    if type(actual) is type(claim.value) and actual == claim.value:
        return Verdict(claim, actual, True, "matches")

    return Verdict(
        claim,
        actual,
        False,
        f"the film says {claim.value!r} ({claim.text!r}); {claim.source.path} says {actual!r}",
    )


def verify_all(claims: list[Claim], root: Path | str) -> list[Verdict]:
    """Check every claim. Returns one :class:`Verdict` per claim, in order."""
    return [verify(claim, root) for claim in claims]


@dataclass(frozen=True)
class UndeclaredNumber:
    """A number visible in a composition that no claim accounts for."""

    written: str
    context: str


def undeclared_numbers(
    html: str,
    claims: list[Claim],
    *,
    ignore: frozenset[int | str] = frozenset(),
) -> list[UndeclaredNumber]:
    """
    Find numbers on screen that no claim accounts for.

    This is the half that makes the guard worth having. Checking only declared
    claims protects the numbers someone thought to declare — never the one that
    was typed into a keyframe at midnight and then went stale.

    Parameters
    ----------
    html : str
        The composition markup.
    claims : list[Claim]
        The declared claims. A number is accounted for when it equals a claim's
        value or appears inside a claim's text.
    ignore : frozenset of int or str
        Values that are legitimately on screen without being claims about the
        project — a year in a wordmark, a version number. Passed explicitly so
        each exemption is written down somewhere a reviewer sees it. A whole
        number exempts every way of writing it; a string exempts that written
        form, which is the only way to name a fraction such as ``"3.5"``.

    Returns
    -------
    list[UndeclaredNumber]
        One entry per unaccounted number, with surrounding text so the frame
        can be found.
    """
    parser = _parsed(html)
    text = parser.text
    declared_values = {claim.value for claim in claims}
    # Whole numbers, not a substring of the claims' text: ``"16" in "167 kinds"``
    # is true, so a stale 16 on screen was accounted for by a claim about 167.
    declared_written = set(numbers_in(" ".join(claim.text for claim in claims)))

    found: list[UndeclaredNumber] = []
    cursor = 0
    # Chunk by chunk: two neighbouring elements are joined by a space in
    # ``text``, and "<b>167</b><b>960</b>" is two numbers, never one in the
    # thousands.
    written_on_screen = (w for chunk in parser.chunks for w in numbers_in(_collapsed(chunk)))
    for written in written_on_screen:
        # From the cursor, so that a number shown twice is placed twice.
        at = text.find(written, cursor)
        if at != -1:
            cursor = at + len(written)
        parsed = _as_int(written)
        if parsed is not None and (parsed in declared_values or parsed in ignore):
            continue
        if written in ignore:
            continue
        if written in declared_written:
            continue
        # Context, not just the digits: a bare "167" in a failure report does
        # not tell anyone which scene to re-cut.
        start, end = max(0, at - 40), min(len(text), at + len(written) + 40)
        found.append(UndeclaredNumber(written, text[start:end].strip()))
    return found


def parse_ignore(spec: str) -> frozenset[int | str]:
    """
    Read a list of exemptions as a person types it on a command line.

    Comma-separated, or semicolon-separated as soon as a semicolon appears, so
    a French decimal such as ``3,5`` can be named. A whole number exempts every
    way of writing it; anything else that reads as a number is kept in its
    written form, which is how ``3.5`` is exempted.

    Until 0.5.2 the command line kept only the pieces made of digits and
    dropped the rest without a word: ``--ignore 3.5`` or ``--ignore -5``
    exempted nothing, and ``--ignore 2O26`` with a letter O exempted nothing
    and said so nowhere.

    Raises
    ------
    ValueError
        If a piece is not a number as :func:`numbers_in` reads one.
    """
    pieces = [p.strip() for p in spec.split(";" if ";" in spec else ",")]
    out: set[int | str] = set()
    for piece in pieces:
        if not piece:
            continue
        if numbers_in(piece) != [piece]:
            raise ValueError(f"--ignore {piece!r} is not a number as it would appear on screen")
        parsed = _as_int(piece)
        out.add(parsed if parsed is not None else piece)
    return frozenset(out)


@dataclass
class ClaimReport:
    """Both directions of the check, for one film, in one object CI can read."""

    verdicts: list[Verdict] = field(default_factory=list)
    undeclared: list[UndeclaredNumber] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when every claim holds and nothing unaccounted is on screen."""
        return all(v.ok for v in self.verdicts) and not self.undeclared

    def lines(self) -> list[str]:
        """Human-readable findings, worst first. Empty when :attr:`ok`."""
        out = [f"FAIL {v.detail}" for v in self.verdicts if not v.ok]
        out += [f"UNDECLARED {u.written!r} in {u.context!r}" for u in self.undeclared]
        return out


def as_claim(raw: dict[str, Any]) -> Claim:
    """
    Build a :class:`Claim` from its YAML/JSON form.

    Parameters
    ----------
    raw : dict
        Keys ``text``, ``value``, and ``source`` (itself ``path`` / ``method``
        / optional ``selector``).

    Returns
    -------
    Claim

    Raises
    ------
    KeyError
        If a required key is absent — a half-written claim must not load as a
        claim that happens to pass.
    ValueError
        If the method is unknown, a selector the method needs is empty, or
        the value's type does not fit the method: a whole number for a count,
        the quoted text for ``literal``.
    """
    src = raw["source"]
    text, value = raw["text"], raw["value"]
    path, method = src["path"], src["method"]
    selector = src.get("selector", "")
    if selector is None:
        selector = ""
    where = f"claim {text!r}"
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{where}: text must be the words on screen")
    if not isinstance(path, str) or not path:
        raise ValueError(f"{where}: source.path must be a path")
    if method not in METHODS:
        raise ValueError(
            f"{where}: unknown method {method!r}; expected one of {', '.join(METHODS)}"
        )
    if not isinstance(selector, str):
        raise ValueError(f"{where}: selector must be text, got {type(selector).__name__}")
    # The value's type follows from the method, and is checked here rather
    # than discovered at verify time. A count written as ``"167"`` failed
    # every check with a message reading as drift; ``yes`` loaded as ``True``
    # and equalled 1.
    if method == "literal":
        if not isinstance(value, str) or not value:
            raise ValueError(f"{where}: a literal claim's value is the quoted text")
    elif isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{where}: a {method} claim's value is a whole number, got {value!r}")
    if method in _NEEDS_SELECTOR and not selector:
        raise ValueError(f"{where}: {method} needs a selector")
    return Claim(
        text=text,
        value=value,
        source=ClaimSource(path=path, method=method, selector=selector),
    )
