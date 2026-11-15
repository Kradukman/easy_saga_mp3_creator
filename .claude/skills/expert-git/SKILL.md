---
name: expert-git
description: Git rules for this project (Easy Saga MP3 Creator). Use after finishing a coherent piece of work (a feature step, a bug fix, a refactor, a folder move), before starting a risky change on top of uncommitted work, and whenever about to run any git command. Claude decides on its own when to commit, following these rules; pushing, merging into main and anything that rewrites history still need the user's request.
---

# Expert git

The user lets Claude decide when to commit. Commit often enough that every coherent step can be
found, reviewed and reverted on its own; never commit work that is broken or half done.

## 1. When to commit (Claude decides)

Commit **as soon as one coherent unit of work is finished and verified**:
- a feature step that works on its own (e.g. "Actors core: model, storage, tests");
- a bug fix with its test;
- a refactor or a folder move (in a commit of its own, see below);
- a skill or documentation change.

Before each commit, all of these must be true:
- `.venv/bin/pytest -q` passes (run it; never commit on a red suite);
- if user-visible strings changed: `easy_saga_fr.ts` is updated, nothing unfinished, `.qm` recompiled;
- the code index is regenerated (`tests/test_code_index.py` passes) and `docs/architecture/feature_map.md`
  is updated when a feature, file or flow changed (see `expert-software-architect`);
- the change matches what the user approved (a plan still under discussion is not committed).

Commit **before** starting a risky change (big refactor, mass rename, file moves) when there is
finished, verified work in the tree: it gives a clean point to come back to.

Do **not** commit:
- failing or skipped tests, code that does not run, debugging leftovers;
- a step the user is still reviewing or asked to wait on;
- work in progress "just to save it", unless the user asks for a WIP commit.

## 2. One logical change per commit

- A commit does one thing that its message can say in one line. Several steps of a plan are
  several commits, in order (core, then UI, then translations is fine when each passes the tests).
- **File moves and renames get their own commit**, with no content change beyond the import
  updates they force, so git follows the history (`git log --follow`).
- Formatting-only or translation-only changes go in their own commit when they are large.
- Never mix the user's own unrelated edits into a commit: if `git status` shows files changed
  outside the task, leave them out and mention them in the answer.

## 3. What to stage

- Stage **explicit paths** (`git add src/easy_saga/ui/project/actors tests/test_project_actors.py`);
  never `git add -A` / `git add .` without reading `git status` first.
- Review before committing: `git status` and `git diff --staged --stat` (and the diff itself for small
  changes). Check that new files are in and that nothing unwanted is.
- Never commit:
  - `.venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `.DS_Store` and other OS/editor files;
  - `features_txt/` and `example/` (local only: the user's specs and authors' real scripts, not to publish);
  - project folders or files written by tests or screenshots (`*.esaga`, scratch files);
  - secrets, tokens, personal data (emails, contacts) in code, fixtures or messages.
- Do commit: source, tests, `.claude/skills/`, `pyproject.toml`, and the compiled translations
  `src/easy_saga/i18n/*.qm` (they are package data, shipped with the app).

## 4. Commit messages

- English, imperative, a summary of at most 72 characters that says what changes for the user or the
  code: `Add actors to the project: contacts and who plays whom`.
- A blank line, then a short body: why, and what a reader needs to know (main files, behavior,
  limits). No list of every file.
- End with the attribution lines given in the conversation's system reminder (e.g. `Co-Authored-By:`),
  when one is present.
- Pass the message with a heredoc so line breaks are kept:
  ```bash
  git commit -m "$(cat <<'EOF'
  Summary line

  Body.

  Co-Authored-By: …
  EOF
  )"
  ```

## 5. Branches

- Do not commit on `main` directly: when work starts on `main`, first create a branch named after the
  work, `feature/<short-topic>` or `fix/<short-topic>` (`git switch -c feature/actors`).
- Keep committing on that branch. **Merging into `main` happens only when the user asks.**
- One branch per feature or theme; start a new one from `main` for unrelated work (ask if the
  current branch still has unmerged work and it is unclear where the new work belongs).

## 6. Never without an explicit request from the user

- `git push` (and anything that publishes: tags, releases, pull requests);
- merging into `main`, deleting branches;
- rewriting history: `--amend` of a commit already pushed or not made in this session, `rebase`,
  `reset --hard`, `push --force`, `filter-branch`, `checkout -- <file>` / `restore` on the user's changes;
- `--no-verify` or any way to skip hooks; changing `git config`.

If a commit hook fails: fix the cause, stage again and make a **new** commit (no `--amend`, no
`--no-verify`).

## 7. Tell the user

After committing, say it in one short line per commit: short hash and summary
(`a1b2c3d Add actors to the project`). If something was deliberately left uncommitted (user's
unrelated edits, a failing test, a step waiting for review), say what and why.
