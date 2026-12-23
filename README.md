# LocalSong

A private, fully offline AI music-generation studio for Windows — a local
alternative to cloud song generators. Your prompts, lyrics, audio and models
never leave the computer.

![status](https://img.shields.io/badge/inference-100%25%20local-7c4dff)
![platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-22d3ee)
![licence](https://img.shields.io/badge/licence-MIT-8b5cf6)

---

## Screenshots

Real screens from this Windows machine, CPU only, one model installed. Nothing mocked.

| Home | Create |
| --- | --- |
| ![Home](docs/screenshots/home.png) | ![Create](docs/screenshots/create.png) |

| Models | Lyrics studio |
| --- | --- |
| ![Models](docs/screenshots/models.png) | ![Lyrics studio](docs/screenshots/lyrics-studio.png) |

| Library |
| --- |
| ![Library](docs/screenshots/library.png) |

---

## What it does

- Generates **original songs and instrumentals** with open-weight models running
  through PyTorch on your own CPU/GPU.
- **Lyrics-conditioned songs with AI vocals** where the checkpoint supports it
  (ACE-Step 1.5, HeartMuLa, YuE2).
- **Instrumental generation** and melody conditioning (MusicGen).
- **Custom lyrics**, section tags, genre/mood/instrument direction, BPM, key,
  language, vocal style, duration, seed.
- **Continue, variation and cover** workflows on models that implement them.
- A real **model manager**: sizes, licences, hardware fit, resumable downloads,
  checksum verification, import from a folder, load/unload, delete.
- A **library, playlists, favourites, persistent player** with waveforms,
  seeking, playback speed and downloads.
- A **Lyrics Studio** that works with no LLM at all, plus optional local GGUF
  lyric generation.
- **Local audio tools**: trim, normalise, convert, concatenate.

Nothing is simulated. There is no cloud API, no account, no telemetry, and no
prerecorded audio pretending to be a model.

---

## Requirements

| Item | Minimum | Notes |
| --- | --- | --- |
| OS | Windows 10 / 11 | Linux and macOS run the same Python/Node code |
| Python | 3.10+ (3.12 recommended) | `python.org` build, "Add to PATH" |
| Node.js | 20+ | only for building the interface |
| RAM | 8 GB (16 GB for 2B models) | 32 GB for XL/YuE2 |
| GPU | optional | NVIDIA CUDA, ROCm, Intel XPU or Apple MPS via PyTorch |
| Disk | 8 GB free + model weights | ACE-Step 2B ≈ 14 GB, ACE-Step XL ≈ 28 GB, YuE2 ≈ 7 GB, MusicGen ≈ 5 GB |
| FFmpeg | recommended | MP3/FLAC export, trimming, normalisation |

CPU-only inference works but is slow. LocalSong never pretends otherwise: every
model card shows real RAM/VRAM needs and refuses to load when the machine cannot
run it.

---

## Install

```bat
install.bat
```

The installer checks Python, disk space and FFmpeg; creates `.venv`; installs
backend dependencies; installs and builds the interface; writes `.env` with a
local secret; creates the database and folders; and prints a verification
report. It **never downloads model weights**.

Then install an AI runtime. You do not need a terminal for this: open **Settings →
Backend packages** and press **Install** next to the runtime you want (the Models
page offers the same button on any card that says *Runtime not installed*). The
commands run inside LocalSong's own Python and their output streams into the page.

The command line does exactly the same thing, for unattended setups:

```bat
.venv\Scripts\python.exe tools\install_backend.py --check
.venv\Scripts\python.exe tools\install_backend.py --backend musicgen   :: PyTorch + Transformers
.venv\Scripts\python.exe tools\install_backend.py --backend acestep    :: ACE-Step 1.5
.venv\Scripts\python.exe tools\install_backend.py --backend heartmula  :: HeartMuLa
.venv\Scripts\python.exe tools\install_backend.py --backend yue       :: YuE2
.venv\Scripts\python.exe tools\install_backend.py --backend llm       :: lyrics LLM bindings
```

Start it:

```bat
start.bat
```

Open <http://127.0.0.1:8420>, go to **Models**, review size/licence/hardware,
then download a checkpoint. Weights go to `models/` (configurable).

Stop it with `stop.bat` (kills exactly the PID recorded by `start.bat`) or
Ctrl+C.

`update.bat` refreshes dependencies and rebuilds the interface without touching
your songs, lyrics, playlists or models.

---

## Models

All checkpoints are open-weight and run locally. Licences are shown in the app
before a download starts.

| Family | Checkpoints | Purpose | Licence |
| --- | --- | --- | --- |
| **ACE-Step 1.5** (primary) | 2B SFT, 2B Turbo, 2B Base, XL SFT, XL Turbo — `ACE-Music/*` | Text-to-music, lyrics, vocals, instrumental, cover, repaint, continuation (Base), stems (Base) | MIT |
| **ACE-Step 1.5 Vocals LoRA** | 2B Base + `TTS-AGI/acestep-vocals-lora` (14.3 GB) | A cappella vocals generator: unaccompanied sung vocals in the 50+ ACE-Step languages, including Bengali (`bn`) | Apache-2.0 |
| **HeartMuLa** | OSS 3B, RL OSS 3B | Lyrics-to-song, multilingual vocals, genre + structure control | Apache-2.0 |
| **YuE2** | YuE2 3B | Full songs with symbolic planning, covers, 48 kHz stereo | **CC BY-NC 4.0** (weights) |
| **MusicGen** | Small, Medium, Large, Melody | Instrumental text-to-music, melody conditioning | **CC BY-NC 4.0** (weights) |
| **ACE-Step 1.5 GGUF** | Turbo Q8_0 with the 1.7B or 4B planner — `Serveurperso/ACE-Step-1.5-GGUF` | Same songs as ACE-Step, run by the native acestep.cpp GGML runtime | MIT |
| **ACE Music V1 Flash** | Q8_0 (6.77 GB, recommended) and Q4_0 (4.89 GB) self-contained GGUFs for audio.cpp — `audio-cpp/ACE-Music-V1-Flash-GGUF` | Songs up to ten minutes at 48 kHz stereo, vocals in 30 languages or instrumental | ACE Music v1 Flash Community Licence |
| **MiniMax Music 3** | Q8_0 GGUF package for audio.cpp (`audio-cpp/MiniMax-Music3-GGUF`, 12.6 GB); full diffusers set (53.4 GB) catalogued | Songs up to five minutes with vocals, conditioned on lyrics and a style description | MiniMax community licence |
| **MOSS-SoundEffect v2** | Q8_0 (4.0 GB) and BF16 (6.63 GB) GGUFs for audio.cpp — `audio-cpp/audio.cpp-gguf` | Sound effects (ambience, urban scenes, creatures, human actions) from English or Chinese prompts, up to 30 s at 48 kHz mono | Apache-2.0 |
| **ACE-Step v1** | 3.5B (`ACE-Music/ACE-Step-v1-3.5B`, 7.7 GB) | Original ACE-Step text-to-music, lighter than 1.5. No GGUF published | Apache-2.0 |
| **Stable Audio 3 Small** | GGUF set for sa3.cpp (1.15 GB: DiT, SAME, conditioner, T5Gemma, tokenizer); gated diffusers set (3.3 GB) catalogued | 0.5B music DiT with a T5Gemma text encoder | Stability AI Community Licence |

**Catalogue-only entries.** The original diffusers checkpoints — MiniMax Music 3
(53.4 GB) and Stable Audio 3 Small (3.3 GB, gated) — and ACE-Step v1 are listed
with their real repository, size, licence and gating, and their weights can be
downloaded, paused, verified and deleted like any other model. No adapter exists
for those three weight formats, so the app labels them *adapter not implemented*
and refuses generation instead of queueing a job that cannot finish. Their GGUF
conversions **are** runnable (see below); ACE-Step v1 has no GGUF conversion and
is catalogued only.

### GGUF checkpoints and their runtimes

GGUF is a quantised container format, so every GGUF set needs a runtime that reads
it. LocalSong integrates three, and installs them from the app — no terminal,
no `pip`, no copying build commands out of a README:

| Runtime | Runs | Binaries | Install |
| --- | --- | --- | --- |
| [acestep.cpp](https://github.com/ServeurpersoCom/acestep.cpp) | ACE-Step 1.5 GGUF | `ace-lm`, `ace-synth` | source build (CMake + C++17) |
| [audio.cpp](https://github.com/0xShug0/audio.cpp) | ACE Music V1 Flash, MiniMax Music 3 and MOSS-SoundEffect v2 GGUFs | `audiocpp_cli` | upstream prebuilt release |
| [sa3.cpp](https://github.com/betweentwomidnights/sa3.cpp) | Stable Audio 3 GGUF | `sa3-generate` | upstream prebuilt release |

**Settings → Backend packages → Install** downloads the prebuilt archive (or
clones and builds with CMake when the project publishes no build for your
platform) into `third_party/`, streams the log into the page, and reports the real
exit code. If an archive is unavailable and CMake is missing, the install fails
with a message that says so instead of appearing to work. `python
tools/install_backend.py --backend audiocpp` does the same from a terminal.

Each runtime can also be pointed at an existing build:

```
LOCALSONG_ACESTEP_CPP=D:\tools\acestep.cpp
LOCALSONG_AUDIOCPP=D:\tools\audio.cpp
LOCALSONG_SA3_CPP=D:\tools\sa3.cpp
```

What each set needs on disk:

* **ACE-Step 1.5 GGUF** — text encoder, planner LM, DiT and VAE. The app inspects
their GGUF headers (architecture, tensor count, quantisation) and refuses to
generate until all four are present.
* **ACE Music V1 Flash GGUF** — one self-contained file (`ace-music-v1-flash-q8_0.gguf`
  or `q4_0.gguf`) holding the language model, text encoders, DiT, decoder and
  lyric-language classifier.
* **MiniMax Music 3 GGUF** — the audio.cpp component package: language model, flow
  transformer, RVQ depth decoder, condition encoder, vocoder, plus `config.json`,
  `config/*.json` and the tokenizer.
* **MOSS-SoundEffect v2 GGUF** — one self-contained file in
  `MOSS-SoundEffect-v2-GGUF/` holding the Qwen3 text encoder, DiT, DAC decoder,
  tokenizer and model specification.
* **Stable Audio 3 GGUF** — five files: DiT, SAME autoencoder, conditioner sidecar,
T5Gemma text encoder and tokenizer vocabulary.

Anything already downloaded elsewhere can be dropped into the family folder under
`models/` or imported from the Models page. Without its runtime a GGUF model still
downloads, verifies and deletes normally, but generation is refused with the name
of the runtime that is missing — never a job that dies halfway.

### Honest capability notes

- **MusicGen does not sing.** It is offered for instrumental work only; lyric
  requests are rejected by the API rather than silently ignored.
- **MOSS-SoundEffect v2 makes sound effects, not songs.** It is prompted in
  English or Chinese and produces up to 30 seconds of 48 kHz mono audio.
- **YUE2 / YuE weights are non-commercial.** Personal and creator use — including
  monetising your own songs — is allowed under the model licence; companies need
  a separate licence from the authors. The app says so in the model card, in the
  download dialog and in the track metadata.
- **XL ACE-Step checkpoints need ≥ 12 GB VRAM** and are not advertised as
  CPU-capable.
- **HeartMuLa's official pipeline expects CUDA.**
- **For Bengali vocals, use ACE-Step 1.5** (full songs) or the **Vocals LoRA** (a cappella).
  Select Bengali (`bn`) in the studio; ACE-Step supports 50+ languages including Bengali.
- The 5 Hz language models (0.6B / 1.7B / 4B) ship with the ACE-Step core bundle;
  LocalSong picks one that fits the selected quality profile.
- The Vocals LoRA runs on the ACE-Step 2B Base checkpoint and disables `dcw`
  (`dcw_enabled=False`), which is required for the CFG checkpoint to produce
  intelligible lyrics. It defaults to 50 steps and guidance 7.0.

Model selection for quality: **XL SFT → XL Turbo → 2B SFT → 2B Turbo** (ACE-Step),
then HeartMuLa RL, then YuE2, then MusicGen. The app recommends the highest-ranked
checkpoint your hardware can actually load. The Vocals LoRA is a specialised
a cappella option, not the general recommendation.

---

## Quality profiles

| Profile | Checkpoint/sampling | Memory behaviour |
| --- | --- | --- |
| **High quality** | Highest compatible checkpoint, full step count, largest LM that fits, lossless output | No extra quantisation |
| **Balanced** | Good checkpoint + default guidance, smaller LM | Default |
| **Low memory** | Fewer steps (e.g. 8 for ACE-Step Turbo), smallest LM, INT8/offload where the backend supports it | CPU offload, reduced batch |

If the hardware cannot run the chosen profile, LocalSong explains why and does
not swap in a weaker model on your behalf.

---

## Offline guarantees

After installation and model downloads, everything works with the network off.

- `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, `DIFFUSERS_OFFLINE` and telemetry
  flags are set before any model library is imported.
- Every Transformers load uses `local_files_only=True`; engines never resolve a
  repository over the network.
- Model files are resolved from explicit local paths (or, for YuE2, the HF cache
  populated by the download manager).
- The **only** component that opens a socket is the download manager, and only
  when you explicitly start a download.
- The interface bundles all assets: system fonts, no CDN, no analytics.
- `/api/system/status` reports the offline flag, shown in the sidebar.

---

## Architecture

```
LocalSong/
├─ install.bat / start.bat / stop.bat / update.bat
├─ requirements.txt .env.example pytest.ini README.md CHECKLIST.md
├─ backend/
│  ├─ run.py                 uvicorn entry point (writes data/localsong.pid)
│  ├─ manage.py              init / verify / doctor / models CLI
│  └─ localsong/
│     ├─ config.py           env bootstrap, offline enforcement
│     ├─ db.py models.py     SQLAlchemy 2.0 + SQLite (WAL)
│     ├─ schemas.py          Pydantic contracts
│     ├─ hardware.py         CPU/RAM/disk/GPU/backends detection
│     ├─ registry.py         checkpoint catalogue (sizes, licences, caps)
│     ├─ downloader.py       resumable HF downloads + SHA-256 manifests
│     ├─ manager.py          install/import/load/unload/delete, compatibility
│     ├─ audio.py            ffmpeg + libsndfile, waveforms, artwork
│     ├─ lyrics_llm.py       optional llama.cpp lyric generation
│     ├─ engines/            base contract + ace-step / heartmula / yue2 / musicgen
│     ├─ generation/         request builder, queue, worker, persistence
│     ├─ routers/            system, models, generate, tracks, playlists,
│     │                      lyrics, edits, settings, events (WebSocket)
│     └─ main.py             app factory, security middleware, static serving
├─ frontend/                 React 18 + TS + Vite + Tailwind
│  └─ src/{pages,components,lib}
├─ data/                     database, music, artwork, lyrics, cache, logs
└─ models/                   downloaded checkpoints
```

Adding a model family = write an adapter in `engines/`, add specs to
`registry.py`, register it in `engines/__init__.py`. Nothing else changes.

### Generation pipeline

1. `POST /api/generate` validates the request, the model, the capabilities and
   the hardware, then enqueues a job (HTTP 400 with a reason on failure).
2. A worker thread moves the job through `checking_hardware → loading_model →
   processing → generating → decoding_audio → saving`.
3. Progress arrives over `/ws` (and through polling) only when the backend
   reports it; otherwise the stage is sent as indeterminate.
4. Audio is stored under `data/music`, artwork and waveform cached, metadata
   written to SQLite, and the track is published to the library.
5. Cancellation is cooperative; a backend that cannot be interrupted discards its
   output instead of saving a song you cancelled.

---

## Configuration (`.env`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `LOCALSONG_HOST` / `LOCALSONG_PORT` | `127.0.0.1` / `8420` | Bind address (loopback only) |
| `LOCALSONG_DATA_DIR` | `./data` | Database, audio, artwork, logs |
| `LOCALSONG_MODELS_DIR` | `./models` | Checkpoint folder (also editable in Settings) |
| `LOCALSONG_OUTPUT_FORMAT` | `wav` | `wav`, `flac`, `mp3` |
| `LOCALSONG_DEVICE` | `auto` | `cpu`, `cuda`, `rocm`, `mps`, `xpu` |
| `LOCALSONG_CPU_THREADS` | `0` (auto) | Thread cap for inference |
| `LOCALSONG_MAX_CONCURRENT_JOBS` | `1` | Parallel jobs |
| `LOCALSONG_QUALITY_PROFILE` | `balanced` | Default profile |
| `LOCALSONG_OFFLINE` | `1` | Enforce offline libraries |
| `LOCALSONG_ALLOW_DOWNLOADS` | `1` | Permit the download manager |
| `LOCALSONG_LLM_MODEL` | empty | GGUF file for lyric generation |
| `LOCALSONG_ACESTEP_CPP` | empty | acestep.cpp checkout or build folder; without it GGUF checkpoints stay disabled |

---

## API

Interactive docs: <http://127.0.0.1:8420/api/docs>.

| Area | Endpoints |
| --- | --- |
| System | `GET /api/health`, `/api/system/status|hardware|storage|memory|version`, `GET /api/system/folders` |
| Models | `GET /api/models`, `POST /api/models/download`, `POST /api/models/downloads/{id}/pause|resume|cancel`, `POST /api/models/{id}/load`, `POST /api/models/unload`, `DELETE /api/models/{id}`, `GET /api/models/{id}/verify`, `POST /api/models/import` |
| Generation | `POST /api/generate`, `GET /api/jobs`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`, `GET /api/jobs/{id}/log`, `POST /api/uploads` |
| Library | `GET /api/tracks`, `PATCH /api/tracks/{id}`, `DELETE`, `GET /api/tracks/{id}/audio|artwork|waveform|download` |
| Playlists | `GET/POST /api/playlists`, `GET/PATCH/DELETE /api/playlists/{id}`, `POST/DELETE /api/playlists/{id}/tracks`, `PUT /api/playlists/{id}/order` |
| Lyrics | `GET/POST /api/lyrics`, `PATCH/DELETE /api/lyrics/{id}`, `POST /api/lyrics/generate`, `GET /api/lyrics/llm/status` |
| Tools | `POST /api/tools/trim|normalize|convert|concat` |
| Realtime | `WS /ws` (job and library events) |

Mutations require the `X-LocalSong-Client: desktop` header and a loopback Origin;
the server binds to 127.0.0.1 and rejects foreign `Host` headers.

---

## Testing

```bat
.venv\Scripts\python.exe -m pytest -q
```

56 tests cover startup, hardware detection, registry integrity, model
compatibility gating, the full generation pipeline (queue → worker → engine →
audio → library), cancellation, failure handling, capability rejection, library
and playlist management, lyrics, audio utilities, range streaming, security and
offline configuration. The neural network is replaced by a deterministic mock in
those tests; **real inference is verified separately** with:

```bat
.venv\Scripts\python.exe tools\verify_generation.py --model musicgen-small --seconds 4 --yes
```

That script downloads the real weights through the normal manager, runs the real
engine, and prints the resulting file, duration and stream check.

---

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| "The interface is not built yet" | `npm --prefix frontend run build` |
| Model card says *Runtime not installed* | Press **Install runtime** on the card, or **Settings → Backend packages** |
| Delete says the file is still in use | It is not: a file held open by playback is queued in `data/pending-deletions.json` and removed on the next start or delete |
| GGUF model says *acestep.cpp is not installed* | Build acestep.cpp and set `LOCALSONG_ACESTEP_CPP` to the checkout or its `build` folder, then restart |
| "Needs a GPU with N GB VRAM" | Real limit. Use a CPU-capable checkpoint (ACE-Step 2B Turbo, MusicGen Small/Medium) or a smaller model |
| GPU out of memory | Low memory profile, shorter duration, smaller checkpoint, close other GPU apps |
| MP3/FLAC export or trimming unavailable | Install FFmpeg and restart |
| Port 8420 busy | `set LOCALSONG_PORT=8430` in `.env`, then `start.bat` |
| Downloads disabled | `LOCALSONG_ALLOW_DOWNLOADS=1` in `.env` |
| Slow generation | Expected on CPU. Check Settings → Hardware; a CUDA GPU is 10–50× faster |
| Download twice the advertised size | Hugging Face repositories often ship both `model.safetensors` and `pytorch_model.bin`. Both are fetched so the checkpoint is complete; the size shown in the app comes from the repository itself |

Logs: `data/logs/job-<id>.log` per generation, plus the console output.

---

## Privacy and security

- Loopback-only binding; foreign `Host` headers and cross-origin mutations are
  rejected; uploads are extension- and decode-validated; file access is by opaque
  id, never by user-supplied path.
- No telemetry, analytics, accounts or cloud storage.
- Generated audio and lyrics stay in `data/`.

## Licence

LocalSong's own code is MIT — see [LICENSE](LICENSE). Model weights keep their
upstream licences: ACE-Step (MIT), HeartMuLa (Apache-2.0), YuE2 and MusicGen
(CC BY-NC 4.0). Read the model card before commercial use — the app links to it
on every model page.
