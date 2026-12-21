# CLAUDE.md

Instructions for Claude Code in this repository. The design is in
`docs/jido-design.md` and serves as the reference for behavior. Each
task comes in the prompt. Read the sections the prompt names before
writing code, and do that task. The design doc is long. Find a
section by its numbered heading with grep, then read that range
instead of the whole file.

## Project

Jido (自動) generates Anki Japanese vocabulary cards. This repository is
a from-scratch rebuild of the reference at github.com/Voduu/jido (commit
65acd37). The reference is read-only. Compare behavior with it. Its
layout is not copied. Stack: Python 3.12 or later, SQLite (WAL mode,
foreign keys on), FastAPI, Docker on Unraid.

## Before any task counts as finished

Run all three, and fix every failure:

    ruff check
    ruff format
    pytest

Run them from the activated `.venv`. The project does not use uv, so
do not use `uv run` (it creates a `uv.lock` file).

A Stop hook runs the same checks at the end of every turn. Fix every
failure it reports.

After a change to a shared part (the database module, the settings
loader, the lookup index, the checker), run the full suite. Report the
files changed, the test results, and any concern or question, so the
result can be reviewed.

## Git workflow

- `main` is protected. Work happens on a branch and reaches `main`
  through a pull request that passes CI.
- Branch names use a prefix and lowercase words joined by hyphens:
  `feature/`, `fix/`, `chore/` or `docs/`. One branch per concept.
- Commit messages are short imperative sentences ("Add suffix fallback").
  One commit holds one reviewed task. Do not commit or push unless the
  prompt asks for it.
- Before a pull request is opened, Devonte runs `/clear` and then
  `/code-review` in a fresh session. The findings he selects become
  ordinary tasks.

## Code conventions

- PEP 8 with 79-character lines. Comments and docstrings stay within 72
  characters (ruff rule W505). Relative imports within packages.
- Type hints on every function. Docstrings follow PEP 257 (tests are
  exempt).
- Named constants instead of magic numbers. Explicit code over compact
  code. Readable and explainable code is the goal: descriptive names,
  short functions, comments where the reason is not visible.
- Core code never calls `input()`. Decisions go through the
  decision-request interface (design doc 4.4).
- The shared code (`jido.resolution`, later `db`, `audio`, `export`
  and `runlog`) gets no new imports of the Japanese-specific code
  (`jido.kana` and `jido.lookup`, later also `jido.cards` and
  `jido.sentences`).
  `tests/unit/test_import_boundary.py` enforces this and lists the
  seven imports that exist today in its allowlist. A new top-level
  package or module under `src/jido` goes into the matching group in
  that test's constants.
- Make only the changes that were requested. Report anything else that
  looks worth changing and wait for a decision.
- Answer a question directly before proposing a solution.

## Data conventions

- Anki note IDs are INTEGER columns. Timestamps are UTC Unix seconds.
- Settings live in `jido.toml` (design doc 11.7). The data folder is read from
  the environment variable `JIDO_DATA_DIR`, with `./data` as the default in
  development (design doc 11.10), and `data/` is listed in `.gitignore`.
- Migrations are numbered SQL files in `migrations/`, and the version
  number lives in `PRAGMA user_version`. Before applying one, the server
  makes a backup with SQLite's backup function
  (`sqlite3.Connection.backup`). A plain file copy of a live database is
  never used, because WAL mode keeps recent writes in a separate file.

## Testing

- Tests live in `tests/unit`, `tests/db` and `tests/integration`. Saved
  API replies and the pinned JMdict extract live in `tests/fixtures`.
  Only tests marked `live` call Anthropic or Azure, and they run by hand.
- Tests marked `full_dictionary` load the real data files (JMdict,
  JmdictFurigana, accents.txt, KANJIDIC2) and run by hand with
  `pytest -m full_dictionary`. A plain `pytest` run, and so the Stop
  hook, leaves out both `live` and `full_dictionary`.
- Functions that depend on time take `now` as an argument.
- Database tests use a fresh in-memory database built from all the
  migration files.
- A bug found later gets a failing test first, then the fix.
- The code that needs thorough tests: lookup and matching (4.2), the
  duplicate check (4.6), the vocabulary checker (6.6), the color
  function (6.9), reading conversion (6.5), migrations, the settings
  loader, and anything that deletes data (the known-word sync).
- Claude Code writes the tests for the code it writes. They are
  thorough and solid: each rule in the design gets tests for normal
  cases, edge cases and failures. Devonte reads them and learns from
  them, and their thoroughness has priority over keeping them short.

## Secrets and data

Never commit `.env`, the database, backups, card audio files or the
hand-edited files (`known_grammar.txt` contains textbook text). The
one exception for audio: the saved test clips in
`tests/fixtures/audio/` are committed (design doc 14.6). Never print
or log an API key.
