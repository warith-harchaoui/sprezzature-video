#!/usr/bin/env python3
"""
When did a film's claim stop being true?

``verify`` says that "169 chart kinds" is false today. The person re-cutting
the film then needs the other half: since which commit, and what that commit
was about, so the fix is a sentence in the film or a revert in the code, not
an afternoon of archaeology.

A claim here is a pure function of one file (a JSON length, a regex count, a
literal), so its truth can only change at a commit that touches that file.
The history is therefore read, not rebuilt: ``git log --follow`` lists the
commits that touched the source (renames followed), ``git show`` hands each
version over, and :func:`sprezzature_video.claims.verify` judges it exactly as
it judges today's file. Nothing is checked out, nothing is built, so no
version is skipped for failing to build, which is what a bisection over
builds has to work around.

The answer names the last version where the claim held and the first one
after it where it failed. A claim that was never true in the history read is
said so; a claim that holds today is left alone.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

import os_helper as osh

from sprezzature_video.claims import Claim, _inside, verify

#: The most versions of one source read for one claim, newest first.
MAX_VERSIONS = 400

#: Between the fields of one commit, and in front of each commit.
_SEP, _RECORD = "\x1f", "\x1e"


@dataclass(frozen=True)
class Version:
    """One commit that touched a claim's source, and the claim's verdict there."""

    commit: str
    date: str
    subject: str
    ok: bool
    actual: int | str | None


@dataclass(frozen=True)
class Blame:
    """Where a claim's truth changed, in the history of its source."""

    claim: Claim
    holds_now: bool
    held_at: Version | None
    broke_at: Version | None
    read: int

    @property
    def sentence(self) -> str:
        if self.holds_now:
            return f"holds: {self.claim.text!r}"
        if self.read == 0:
            return f"no commit holds its source, so nothing dates it: {self.claim.text!r}"
        if self.broke_at is None and self.held_at is not None:
            h = self.held_at
            return (
                f"{self.claim.text!r}: held at {h.commit[:8]} ({h.date}), the last commit of its "
                "source; false since an edit not committed yet"
            )
        if self.broke_at is None:
            return f"never held in the {self.read} versions read: {self.claim.text!r}"
        b = self.broke_at
        # No value to print when the source was deleted, no longer parses, or
        # no longer holds the phrase of a ``literal`` claim.
        made = (
            "where its source no longer supports it"
            if b.actual is None
            else f"which made it {b.actual!r}"
        )
        since = f"false since {b.commit[:8]} ({b.date}, {b.subject!r}), {made}"
        if self.held_at is None:
            return f"{self.claim.text!r}: {since}"
        h = self.held_at
        return f"{self.claim.text!r}: held at {h.commit[:8]} ({h.date}); {since}"


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed in {repo}: {done.stderr.strip()}")
    return done.stdout


def locate(claim: Claim, root: Path | str) -> tuple[Path, str]:
    """The repository holding a claim's source, and the source's path inside it."""
    source = _inside(root, claim.source.path)
    folder = source.parent
    while not folder.exists():
        folder = folder.parent
    repo = Path(_git(folder, "rev-parse", "--show-toplevel").strip())
    return repo, source.resolve().relative_to(repo.resolve()).as_posix()


def history(repo: Path, rel: str, limit: int = MAX_VERSIONS) -> list[tuple[str, str, str, str]]:
    """``(commit, date, subject, path then)`` for each commit touching ``rel``, newest first."""
    # ``-z``: without it git writes "mod\303\250les.json", quotes included, for
    # a name that is not ASCII, and ``git show`` finds no such file.
    out = _git(
        repo,
        "log",
        "--follow",
        "-z",
        f"--max-count={limit}",
        f"--format={_RECORD}%H{_SEP}%cs{_SEP}%s",
        "--name-only",
        "--",
        rel,
    )
    rows = []
    for block in out.split(_RECORD)[1:]:
        head, *names = [part.strip("\n") for part in block.split("\x00") if part.strip("\n")]
        commit, date, subject = head.split(_SEP, 2)
        rows.append((commit, date, subject, names[-1] if names else rel))
    return rows


def at(claim: Claim, repo: Path, commit: str, path: str) -> tuple[bool, int | str | None]:
    """The claim judged against its source as ``commit`` left it."""
    shown = subprocess.run(
        ["git", "-C", str(repo), "show", f"{commit}:{path}"], capture_output=True, check=False
    )
    with osh.temporary_folder(prefix="sprezzature-blame") as tmp:
        target = Path(tmp) / "source"
        if shown.returncode == 0:
            target.write_bytes(shown.stdout)
        moved = Claim(claim.text, claim.value, replace(claim.source, path="source"))
        verdict = verify(moved, tmp)
    return verdict.ok, verdict.actual


def blame(claim: Claim, root: Path | str) -> Blame:
    """Walk the source's history back from today to the last version where the claim held."""
    if verify(claim, root).ok:
        return Blame(claim, True, None, None, 0)
    repo, rel = locate(claim, root)
    newer: Version | None = None
    read = 0
    for commit, date, subject, path in history(repo, rel):
        ok, actual = at(claim, repo, commit, path)
        read += 1
        version = Version(commit, date, subject, ok, actual)
        if ok:
            return Blame(claim, False, version, newer, read)
        newer = version
    return Blame(claim, False, None, None, read)
