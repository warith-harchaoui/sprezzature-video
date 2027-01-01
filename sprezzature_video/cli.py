#!/usr/bin/env python3
"""
sprezzature-video — the command line.

``make-film`` and ``sprezzature-video`` are two spellings of this one group,
both declared in ``[project.scripts]`` and both landing here. They were two
implementations once — an argparse primary and a Click twin — on the reasoning
that argparse is always installed; the suite settled that on 2026-10-25 by
making Click a base dependency in all ten packages, and this header went on
describing the arrangement it replaced.

Everything is delegated to the library, so a sub-command can differ from the
function behind it in wording and never in behaviour.

Installed by default: click is a base dependency, bought on 2026-10-25 when
the argparse twin was dropped, so there is no extra to add for this command.
An install line still asking pip for a ``[cli]`` extra of this package names
one that no longer exists — pip warns and carries on, which is why such a
line can sit in a document for weeks without anybody noticing.

Author
------
`Warith HARCHAOUI, Ph.D. <https://www.linkedin.com/in/warith-harchaoui/>`_
"""

from __future__ import annotations

import sys
from pathlib import Path

import click
from os_helper import envelope

from sprezzature_video import assets as assets_mod
from sprezzature_video import captions as captions_mod
from sprezzature_video import claims as claims_mod
from sprezzature_video import spec as spec_mod
from sprezzature_video._skill import skill_command

#: Shown under the command list. Completion is click's, and worth saying out
#: loud: nobody discovers it by guessing.
_EPILOG = """\
Shell completion:

  \b
  eval "$(_SPREZZATURE_VIDEO_COMPLETE=bash_source sprezzature-video)"   # bash
  eval "$(_SPREZZATURE_VIDEO_COMPLETE=zsh_source sprezzature-video)"    # zsh

Exit codes: 0 the film is still honest, 1 it is not, 2 the call was wrong,
or a tool it needs is missing (ffmpeg, for poster). With --json, the checks
print one envelope, {"ok": true, "data": ..., "error": null}; ok says the
check ran; its verdict is in data.

⭐️ on GitHub: https://github.com/warith-harchaoui/sprezzature-video
"""


class _WrongCall(click.ClickException):
    """What was asked cannot be attempted: exit 2, one line, no traceback."""

    exit_code = 2


def _film(spec_path: str) -> spec_mod.FilmSpec:
    """
    Load a spec, or stop with exit 2.

    The exit code is the reason this exists. An uncaught exception leaves
    Python with status 1, and status 1 is this tool's way of saying the film is
    lying, so a typo in the YAML or a ``sole`` asset with no ``why`` read to a
    gate as a film that had failed its check. The spec was never read at all.
    """
    import yaml

    try:
        return spec_mod.load(spec_path)
    except (ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as exc:
        raise _WrongCall(f"{spec_path}: not a usable film spec: {exc}") from None


class _Group(envelope.Group):
    """The command group: one JSON envelope, one error line (see ``os_helper.envelope``)."""

    # The checks answer yes (0) or no (1); a check that could not run exits 2,
    # the code _WrongCall already gives "the call was wrong".
    exit_codes_on_failure = dict.fromkeys(
        ("verify", "scan", "assets", "prose", "pitch", "calque"), 2
    )


#: The one flag that asks a check for its result as a JSON envelope.
_json_option = click.option(
    "--json", "as_json", is_flag=True, help="Print the result as one JSON envelope."
)


@click.group(
    cls=_Group,
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=_EPILOG,
)
@click.version_option(None, "-V", "--version", package_name="sprezzature-video")
def main() -> None:
    """Check what a film says against the project it describes."""


@main.command()
@click.argument("spec_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--root", default=".", help="Directory claim sources are relative to.")
@_json_option
def verify(spec_path: str, root: str, as_json: bool) -> None:
    """Verify a film's declared claims against the code."""
    film = _film(spec_path)
    if not film.claims:
        # Silence here would read exactly like a film that checks out.
        # Exit 2, the code for "nothing was judged", since 0.5.2. It was 1,
        # the code for a film that lies, which a gate cannot tell apart from
        # a stale number.
        raise _WrongCall(f"{spec_path}: no claims declared — nothing was checked")
    verdicts = claims_mod.verify_all(film.claims, root)
    bad = [v for v in verdicts if not v.ok]
    if as_json:
        # The shape of POST /v1/verify, so the two surfaces read alike.
        envelope.emit(
            {
                "verdicts": [
                    {"text": v.claim.text, "ok": v.ok, "actual": v.actual, "detail": v.detail}
                    for v in verdicts
                ],
                "held": len(verdicts) - len(bad),
                "total": len(verdicts),
                "ok": not bad,
            }
        )
    else:
        for verdict in verdicts:
            click.echo(("ok   " if verdict.ok else "FAIL ") + verdict.detail)
        click.echo(f"\n{len(verdicts) - len(bad)}/{len(verdicts)} claims hold")
    if bad:
        sys.exit(1)


@main.command()
@click.argument("composition", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--spec",
    "spec_path",
    type=click.Path(exists=True, dir_okay=False),
    help="Film spec whose claims account for numbers on screen. Default: no claims.",
)
@click.option(
    "--ignore",
    default="",
    help=(
        "Non-claim values on screen, comma-separated (2026,3.5), "
        "or semicolon-separated when one holds a comma (2026;3,5)."
    ),
)
@_json_option
def scan(composition: str, spec_path: str | None, ignore: str, as_json: bool) -> None:
    """Find numbers on screen that no claim accounts for."""
    declared = _film(spec_path).claims if spec_path else []
    try:
        skip = claims_mod.parse_ignore(ignore)
    except ValueError as exc:
        raise _WrongCall(str(exc)) from None
    html = Path(composition).read_text(encoding="utf-8")
    if not claims_mod.visible_text(html):
        # A composition whose words are all injected by script reads as empty
        # here, and "0 undeclared" would then be a check that never ran.
        raise _WrongCall(f"{composition}: no visible text — nothing was scanned")
    found = claims_mod.undeclared_numbers(html, declared, ignore=skip)
    if as_json:
        # The shape of POST /v1/scan.
        envelope.emit(
            {
                "undeclared": [{"written": u.written, "context": u.context} for u in found],
                "count": len(found),
                "ok": not found,
            }
        )
    else:
        for item in found:
            click.echo(f"UNDECLARED {item.written!r} in {item.context!r}")
        click.echo(f"\n{len(found)} undeclared number(s) on screen")
    if found:
        sys.exit(1)


@main.command()
@click.argument("spec_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--tree", required=True, type=click.Path(), help="The asset tree.")
@click.option("--repo", default=".", help="Root that tracked sources are relative to.")
@click.option("--restore", is_flag=True, help="Copy back absent tracked assets only.")
@_json_option
def assets(spec_path: str, tree: str, repo: str, restore: bool, as_json: bool) -> None:
    """Audit the asset tree a film renders from."""
    film = _film(spec_path)
    if not film.ledger.assets:
        # "0/0 assets in hand" and exit 0 read as a film that can be rebuilt.
        raise _WrongCall(f"{spec_path}: no assets declared — nothing was audited")
    if restore:
        try:
            for line in film.ledger.restore(tree, repo):
                # What was copied back is a note when stdout is one envelope.
                click.echo(line, err=as_json)
        except ValueError as exc:
            raise _WrongCall(str(exc)) from None
    verdicts = film.ledger.audit(tree, repo)
    held = sum(1 for v in verdicts if v.ok)
    if as_json:
        # The shape of POST /v1/assets.
        envelope.emit(
            {
                "verdicts": [
                    {"rel": v.asset.rel, "state": v.state.value, "ok": v.ok, "detail": v.detail}
                    for v in verdicts
                ],
                "report": assets_mod.report(verdicts),
                "held": held,
                "total": len(verdicts),
                "ok": held == len(verdicts),
            }
        )
    else:
        for line in assets_mod.report(verdicts):
            click.echo(line)
        click.echo(f"\n{held}/{len(verdicts)} assets in hand")
    if held != len(verdicts):
        sys.exit(1)


@main.command()
@click.argument("spec_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--lang", required=True, help="Language key in the spec's narration map.")
@click.option("--out", type=click.Path(), help="Output .vtt. Default: stdout.")
@click.option("--translated", is_flag=True, help="Omit voice tags on a translated track.")
def captions(spec_path: str, lang: str, out: str | None, translated: bool) -> None:
    """Write WebVTT from the narration script and the measured audio."""
    film = _film(spec_path)
    if lang not in film.narration:
        known = ", ".join(sorted(film.narration)) or "none"
        raise _WrongCall(f"no narration for {lang!r}; the spec has: {known}")
    try:
        body = captions_mod.write(film.narration[lang], translated=translated)
    except (ValueError, FileNotFoundError) as exc:
        # A line with no timing, or a narration file that is not there: the
        # same refusals the HTTP route turns into a 400.
        raise _WrongCall(str(exc)) from None
    if out:
        Path(out).write_text(body, encoding="utf-8")
        click.echo(out)
    else:
        click.echo(body)


@main.command()
@click.argument("video", type=click.Path(exists=True, dir_okay=False))
@click.option("--out", required=True, type=click.Path(), help="Output .jpg.")
@click.option("--at", type=click.FloatRange(min=0), required=True, help="Frame time in seconds.")
def poster(video: str, out: str, at: float) -> None:
    """Extract a frame of a rendered film as JPEG. Needs ffmpeg on PATH."""
    from sprezzature_video import post

    # Asked before the call, not caught after it: a missing binary is a
    # problem with the machine, not with the film, so it exits 2 like any
    # other wrong call. It used to surface as a FileNotFoundError traceback
    # from deep inside `post`, which reads as a bug in this package.
    try:
        post._ffmpeg()
    except FileNotFoundError as exc:
        raise _WrongCall(f"{exc}. Install ffmpeg, then run poster again.") from None
    try:
        click.echo(str(post.poster(video, out, at=at)))
    except RuntimeError as exc:
        raise _WrongCall(f"ffmpeg could not take a frame of {video}: {exc}") from None


@main.command()
@click.argument("spec_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--root", default=".", help="Directory claim sources are relative to.")
@_json_option
def blame(spec_path: str, root: str, as_json: bool) -> None:
    """Date each false claim: the last commit where it held, the first where it failed.

    Reads the git history of each claim's source with no checkout. Exits 1 when
    a claim is false today, 0 when every claim holds.
    """
    from sprezzature_video import blame as blame_mod

    film = _film(spec_path)
    if not film.claims:
        raise _WrongCall(f"{spec_path}: no claims declared — nothing was dated")
    try:
        found = [blame_mod.blame(c, root) for c in film.claims]
    except RuntimeError as exc:
        raise _WrongCall(str(exc)) from None
    if as_json:
        envelope.emit(
            {
                "claims": [
                    {
                        "text": b.claim.text,
                        "holds": b.holds_now,
                        "held_at": b.held_at.__dict__ if b.held_at else None,
                        "broke_at": b.broke_at.__dict__ if b.broke_at else None,
                        "versions_read": b.read,
                    }
                    for b in found
                ]
            }
        )
    else:
        for b in found:
            click.echo(("ok   " if b.holds_now else "FAIL ") + b.sentence)
    if not all(b.holds_now for b in found):
        sys.exit(1)


@main.command()
@click.argument("composition", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--out",
    default="film-attention",
    show_default=True,
    help="Folder for the frames, the scene heats and the contact sheet.",
)
@click.option("--cta", default="", help="Text of the call to action, when no data-cta marks it.")
@click.option("--model", default=None, help="ONNX attention model (default: ux-laws' own).")
@_json_option
def attention(composition: str, out: str, cta: str, model: str | None, as_json: bool) -> None:
    """Where the eye goes in each scene of a film: does it find the ask?

    COMPOSITION is a HyperFrames index.html. Exits 1 on a warning: a scene's
    message missed or outdrawn, the call to action off the last 20 seconds,
    under 5 seconds there, or missed by the gaze.
    """
    from sprezzature_video import attention as att

    data = att.read_film(Path(composition), Path(out), model, cta)
    if as_json:
        envelope.emit(data)
    else:
        click.echo(att.render(data), nl=False)
    if any(f["rule"] != "FILM206" for f in data["findings"]):
        sys.exit(1)


@main.command()
@click.argument("text_file", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--lang", default="en", type=click.Choice(["en", "fr"]), help="Which charter to apply."
)
@click.option("--strict", is_flag=True, help="Exit 1 on any hard finding, for a pre-commit hook.")
@_json_option
def prose(text_file: str, lang: str, strict: bool, as_json: bool) -> None:
    """Check writing against the charter: one line per line of text.

    The mechanical half only. Whether a sentence earns its place stays a
    human question, and a checker that pretended otherwise would let a green
    tick stand in for a reading.
    """
    from sprezzature_video import charter

    result = charter.measure_text(Path(text_file).read_text(encoding="utf-8"), lang)
    if as_json:
        # The shape of POST /v1/prose.
        envelope.emit(
            {
                "findings": [str(f) for f in result["findings"]],
                "antithesis": result["antithesis"],
                "modals": result["modals"],
                "lines": result["lines"],
                "ok": not result["findings"],
            }
        )
    else:
        for finding in result["findings"]:
            click.echo(str(finding))
        click.echo(f"\n{len(result['findings'])} hard finding(s) over {result['lines']} line(s)")
        click.echo(
            f"{result['antithesis']} reflex antithesis, {result['modals']} modal(s): "
            f"places to read, not verdicts"
        )
    if strict and result["findings"]:
        raise SystemExit(1)


@main.command()
@click.argument("spec_path", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--duration",
    type=click.FloatRange(min=0, min_open=True),
    required=True,
    help="The film's length in seconds.",
)
@click.option(
    "--voice",
    "lang",
    default="",
    help="Read the narration of this language instead of the text on screen.",
)
@_json_option
def pitch(spec_path: str, duration: float, lang: str, as_json: bool) -> None:
    """Check a film explains itself: problem, then solution, then secret sauce.

    Guy KAWASAKI's order. The third beat is the one people get wrong: the
    underlying magic is the single non-obvious thing that makes the solution
    possible, in plain language. A feature list is not it.

    Without ``--voice`` this reads the words on screen: one sentence a scene.
    With it, the narration of that language, which over a sixty-second film is
    eight times as many words and is most of what a viewer actually receives.
    A film can carry the three beats in its scene list and say something else
    out loud, and only the second reading sees that.
    """
    from sprezzature_video import pitch as pitch_mod

    film = _film(spec_path)
    try:
        report = pitch_mod.from_film(film, duration, voice=lang)
    except KeyError as exc:
        # Same reasoning as `calque`: a cut that is absent was never
        # judged, so it must not exit with the code for a failed pitch.
        raise click.UsageError(str(exc.args[0])) from None
    if as_json:
        # The shape of POST /v1/pitch.
        envelope.emit(
            {
                "film": report.film,
                "findings": list(report.findings),
                "beats": {
                    name: {"start": beat.start, "text": beat.text, "source": beat.source}
                    for name, beat in report.beats.items()
                },
                "ok": report.ok,
            }
        )
        raise SystemExit(0 if report.ok else 1)
    for finding in report.findings:
        click.echo(finding)
    if report.ok:
        order = " then ".join(f"{n} at {report.beats[n].start:.1f}s" for n in pitch_mod.BEATS)
        click.echo(f"problem, solution, secret sauce: {order}")
    raise SystemExit(0 if report.ok else 1)


@main.command()
@click.argument("spec_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--from", "first", default="en", help="The language that was written first.")
@click.option("--to", "second", default="fr", help="The language to judge against it.")
@_json_option
def calque(spec_path: str, first: str, second: str, as_json: bool) -> None:
    """Report a second-language cut that reads as a translation of the first.

    A film shot in two languages is two films, and the failure is quiet: every
    line is grammatical, every fact is right, and the second cut sounds like a
    translation because it is one. A reviewer reading a diff of two languages
    sees two columns of unrelated words and cannot tell.

    What is measured is correspondence, never meaning: the share of positions
    where the two cuts hold the same number of sentences and the same numerals
    in the same order. Two scripts written separately do not line up that way.

    A suspicion, not a verdict — it names the positions so the two cuts can be
    read side by side.
    """
    from sprezzature_video import calque as calque_mod

    film = _film(spec_path)
    try:
        report = calque_mod.compare_spec(film, languages=(first, second))
    except KeyError as exc:
        # A missing cut is a usage error (2), not a suspicion (1): the
        # traceback used to exit 1, which a gate reads as "translated".
        raise click.UsageError(str(exc.args[0])) from None
    if as_json:
        # The shape of POST /v1/calque.
        envelope.emit(
            {
                "score": report.score,
                "threshold": calque_mod.CALQUE_SCORE,
                "suspected": report.suspected,
                "report": report.report(),
            }
        )
        raise SystemExit(1 if report.suspected else 0)
    for line in report.report():
        click.echo(line)
    if not report.suspected:
        click.echo(
            f"{film.name}: the {second} cut scores {report.score:.2f} against "
            f"the {first} one, under {calque_mod.CALQUE_SCORE:.2f} — written "
            f"rather than rendered"
        )
    raise SystemExit(1 if report.suspected else 0)


# The skill this package ships, one sub-command away: `sprezzature-video skill --install`.
main.add_command(skill_command)


if __name__ == "__main__":
    main()
