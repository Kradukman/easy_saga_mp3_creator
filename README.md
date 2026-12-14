# Easy Saga MP3 Creator

A desktop app for producing audio sagas (audio dramas), from the script to the finished episode. It runs on your own
computer: the AI models run locally on the CPU, nothing is sent online.

- **Script**: reads Word, OpenDocument, PDF, RTF, Fountain, Final Draft and plain text scripts; finds the scenes,
  characters, dialogs, indications, sound design and music; an editor with dictation; exports to every format.
- **Rushes**: transcribes the recordings (Whisper), links each clip to its dialog, tells the voices apart, finds the
  takes, the bloopers and the missing lines.
- **Edit and Mix**: writes the episode's REAPER project (one track per character, the takes in order, the effect
  chains), and follows REAPER's playhead in the script.
- **Sound design**: a tagged sound library, sounds proposed for each sound cue, a REAPER Media Explorer database.
- **Finish**: subtitles (SRT) aligned to the final mix, and the MP3's tags.

The interface is in English and French. Accessibility: see `src/easy_saga/help/accessibility.en.md`.

## Install

You need **Python 3.11 to 3.14** and, for the montage, [REAPER](https://www.reaper.fm).

```bash
git clone https://github.com/Kradukman/easy_saga_mp3_creator.git
cd easy_saga_mp3_creator
python -m venv .venv
```

Then, with the exact versions the app is tested with:

| System | Command |
|---|---|
| macOS, Linux | `.venv/bin/pip install -c requirements.lock -e .` |
| Windows | `.venv\Scripts\pip install -c requirements.lock -e .` |

On Python 3.11 to 3.13, leave out `-c requirements.lock` (the lock is made with Python 3.14).

**Linux** also needs Qt's system libraries and an audio server (PulseAudio or PipeWire). On Debian or Ubuntu:

```bash
sudo apt install libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
  libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libfontconfig1 libdbus-1-3 libpulse0
```

The AI models (a few hundred MB to a few GB) are downloaded by the app when a feature first needs them (Tools ▸ AI
analysis…, Speech to text…, Sound analysis…). Set `EASY_SAGA_MODELS_FOLDER` to keep them elsewhere.

## Run

```bash
.venv/bin/easy-saga          # or: .venv/bin/python -m easy_saga
```

On Windows: `.venv\Scripts\easy-saga`.

## Develop

```bash
.venv/bin/pip install -c requirements.lock -e ".[dev]"
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q     # the tests (those needing downloaded models skip without them)
.venv/bin/ruff check src tests scripts && .venv/bin/ruff format --check src tests scripts
```

The tests also run on GitHub Actions on macOS, Windows and Linux (`.github/workflows/tests.yml`).

After changing a dependency in `pyproject.toml`, make the lock again with Python 3.14:

```bash
.venv/bin/pip-compile --extra dev --strip-extras --output-file requirements.lock pyproject.toml
```

How the code is organised: `docs/architecture/feature_map.md`.

## License

GPL-3.0-or-later (see `LICENSE`).
