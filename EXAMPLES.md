# Examples

Every example below runs against the same small film spec, a YAML (YAML Ain't
Markup Language, a settings file people edit by hand, one setting per line)
file. It is deliberately tiny: the interesting part is not the YAML, it is what happens when the project
moves underneath it.

```yaml
# film.yaml
name: demo
claims:
  - text: "168 kinds, every one hand-authored."
    value: 168
    source:
      path: sprezzature-figures/sprezzature_figures/catalog/figures.json
      method: json_len
  - text: "30 Laws of UX"
    value: "30 laws"
    source:
      path: sprezzature-ux-laws/references/laws-of-ux.md
      method: literal
      selector: "30 laws"
```

Two claims, two different ways of being true: one is a count read out of a JSON
(JavaScript Object Notation, a text format in which programs store data as
named fields) array, the other a phrase that must appear verbatim in a reference file.

## Verify the claims

```bash
make-film verify film.yaml --root ~/
```

```
ok   matches
ok   matches

2/2 claims hold
```

Exit code 0, for as long as the catalogue holds 168 entries. Now take a film
still saying 127 against that catalogue: the exact thing that happened to the
five films on sprezzature.ai, which said "127" while the catalogue held 167:

```
FAIL the film says 127 ('127 kinds, every one hand-authored.'); sprezzature-figures/sprezzature_figures/catalog/figures.json says 168
ok   matches

1/2 claims hold
```

Exit code 1. The message names both numbers **and** the deciding file, because
whoever reads it has to find the frame to re-cut and the authority to trust.

`blame` then dates the lie from the git history of that file:

```bash
make-film blame film.yaml --root ~/
```

```
FAIL '127 kinds, every one hand-authored.': held at 1b183b2d (2027-01-02); false since f53b31b5 (2027-01-02, 'catalogue: 23 more kinds'), which made it 150
ok   holds: '30 Laws of UX'
```

A spec with no claims at all exits 2, like a spec that does not load (broken
YAML, a `sole` asset with no `why`, a count written as `"167"`): nothing was
checked, so nothing can be said about the film. "0/0 claims hold" with exit 0
would read exactly like a film that checks out.

## Scan for numbers nothing accounts for

`verify` protects the claims somebody remembered to declare. `scan` catches the
one typed into a keyframe at midnight:

```bash
make-film scan composition/index.html --spec film.yaml
```

```
UNDECLARED '960' in 'one implementation, five ways in · 960 tests · nothing has to leave'

1 undeclared number(s) on screen
```

Only *visible* text is read. A stylesheet carries hundreds of lengths and a
script hundreds of offsets; counting them would bury the one assertion that
matters. A year in a wordmark is a legitimate exception, and has to be said out
loud rather than guessed:

```bash
make-film scan composition/index.html --spec film.yaml --ignore 2026
```

## Audit the asset tree

Can this film be rendered again from a clone?

```bash
make-film assets film.yaml --tree _assets --repo .
```

```
missing (1):
  music/track.mp3  licensed track; the whole beat grid is measured off this file
diverged (1):
  figures/bar-grouped.svg  differs from web/img/figures/bar-grouped.svg; the film and the project no longer show the same file. Decide, do not guess.

11/13 assets in hand
```

The groups come in the order a fix wants: `missing`, `diverged`, `not-a-file`,
`no-source`, `restorable`. Assets in hand are not listed. Exit code 1 whenever one asset is
not in hand.

Three classes, and the distinction is the point. A file one `cp` away is not
the same problem as a file that exists nowhere else. **A divergence is never
silently repaired** — when a copy and its source disagree, only a human knows
which one is right, and that refusal is what caught six figures that had been
regenerated out from under four films.

`--restore` copies back the tracked assets that are simply absent, and touches
nothing else.

## Build captions

Captions read the spec's `narration` section, which the two-claim spec above
does not have. Each line gives its `start`, its `text`, and either an `audio`
file (measured) or a `duration` (for a translated track riding on the original
timing):

```yaml
narration:
  en:
    - {start: 0.0, text: "A film said 127.", audio: voice/en-01.wav}
  fr:
    - {start: 0.0, text: "Un film disait 127.", duration: 1.8}
```

```bash
make-film captions film.yaml --lang en --out film.en.vtt
make-film captions film.yaml --lang fr --out film.fr.vtt --translated
```

The text is the narration script the voice was synthesized from, so it is exact
where a transcriber would only be close. The **durations are measured** from
the audio, not typed: the script this generalises hard-coded them, and the day
two stale lines were re-synthesized they moved by 43 and 64 milliseconds with
nothing to notice.

`--translated` omits voice tags, because the W3C (World Wide Web Consortium,
the body that writes the WebVTT standard) reserves `<v Name>` for the track
in the audio's own language.

A line longer than 42 characters is cut into successive cues until every piece
fits, and the line's time is shared between the pieces in proportion to their
length. Without `--out` the WebVTT goes to standard output.

## Take a poster frame

```bash
make-film poster out/film.mp4 --out out/film.jpg --at 7.6
```

Not `--at 0.0` on a film that fades in: that is a frame of empty paper. Pick
the moment the film's strongest line is fully on screen.

## Over HTTP

HTTP (HyperText Transfer Protocol, the protocol a program uses to ask a server
for data) is how a build step in any language reaches the checker.
The same operations and the same answers, because every route calls the same
library functions as the command line:

```bash
pip install sprezzature-video
uvicorn sprezzature_video.api:app --port 8000

curl -s -X POST localhost:8000/v1/scan \
  -H 'content-type: application/json' \
  -d '{"html": "<p>167 kinds, 960 tests</p>", "claims": []}'
```

`/v1/scan`, `/v1/captions` and `/v1/prose` are pure. `/v1/verify`,
`/v1/assets`, `/v1/pitch` and `/v1/calque` read files **on the server**, because a claim is only meaningful against the repository it
describes. `GET /v1/methods` lists the five claim methods and `GET /health`
answers a liveness probe. Interactive documentation is at `/docs`.

The bare `uvicorn` line serves the HTTP routes only: `/mcp` answers 404
there. `sprezzature-video-mcp` serves both on one port: the routes, and the
MCP (Model Context Protocol, the protocol through which AI agents call tools in English) endpoint.

With Docker, `docker compose up -d` serves the same app on port 8000, the
routes and `/mcp` together, and mounts `./work` on `/work`:

```bash
docker compose run --rm api make-film verify /work/film.yaml --root /work
```

## Over MCP

The same routes, as tools an agent calls.

```bash
sprezzature-video-mcp --host 127.0.0.1 --port 8000
```

The MCP endpoint is `/mcp`, mounted on the same FastAPI app. Its nine tools are
the routes' `operation_id`s: `health`, `list_methods`, `scan_composition`,
`verify_claims`, `build_captions`, `audit_assets`, `check_pitch`,
`check_calque` and `check_prose`.

## As a skill

The skill an agent reads ships inside the package, in
`sprezzature_video/skill/` (`SKILL.md` and its `references/`). Nothing is
installed for an agent until you ask:

```bash
sprezzature-video-skill                         # is the copy an agent reads in step?
sprezzature-video-skill --install               # copy it into ~/.claude/skills/sprezzature-video
sprezzature-video-skill --install --agent opencode   # ~/.opencode/skills instead
sprezzature-video-skill --path                  # where pip put it
sprezzature-video skill --install               # the same command, as a sub-command
```

```
sprezzature-video: differs: SKILL.md (/home/you/.claude/skills/sprezzature-video)
Pass --install to copy the shipped skill there.
```

`--install` moves a previous copy to `~/.claude/skills-superseded/` first,
beside the skills folder rather than inside it, so the old copy is not read
as a second skill. From Python, `sprezzature_video.skill_path()` returns the
folder.

## Pitch, calque and prose

These three read the telling rather than the numbers, and are covered with
their output in [README.md](README.md#does-the-film-explain-anything):

```bash
make-film pitch film.yaml --duration 60
make-film pitch film.yaml --duration 60 --voice fr
make-film calque film.yaml --from en --to fr
make-film prose script.txt --lang en --strict
```

`pitch` needs `scenes` and `pitch` in the spec; `--voice` and `calque` need
`narration` for the languages named.

## As a gate

The exit codes are the point. In a pre-commit hook or a CI (continuous
integration, the checks a server reruns on every push) step:

```bash
make-film verify film.yaml --root . || exit 1
make-film scan composition/index.html --spec film.yaml || exit 1
```

A film is the one artefact that makes claims about the code from outside the
code. Nothing else in a repository re-reads it.
