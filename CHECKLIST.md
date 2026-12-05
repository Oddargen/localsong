# LocalSong development checklist

Status is updated as each phase is completed and verified. "Verified" means the
check ran on this machine, not that the code merely exists.

## Phase 1 — Project foundation

- [x] Repository inspected (empty workspace, Windows host)
- [x] `backend/` FastAPI package with modular layout (config, db, models, schemas,
      hardware, audio, registry, downloader, manager, engines, generation, routers)
- [x] SQLite + SQLAlchemy 2.0 with WAL, foreign keys, migrations by `create_all`
- [x] Local `.env` configuration with offline-first defaults
- [x] Storage layout (`data/music`, `artwork`, `cache`, `logs`, `uploads`, `models`)
- [x] React + TypeScript + Vite + Tailwind + Lucide frontend, dark design system
- [x] Application launches and serves API + built interface from one origin
- [x] Verified: `pytest` suite, `tsc --noEmit`, `npm run build`, live HTTP

## Phase 2 — Model infrastructure

- [x] Model registry with 12 checkpoints across 4 families, sizes, licences,
      capabilities, RAM/VRAM requirements
- [x] Resumable download manager (HF snapshot, pause/resume/cancel, byte progress,
      SHA-256 manifest, duplicate prevention, explicit size confirmation)
- [x] Model import from a local folder (copied into the managed tree)
- [x] Verify (re-hash against manifest), delete (shared components preserved)
- [x] Hardware detection: CPU name/cores, RAM, disks, GPU via torch + nvidia-smi,
      acceleration backends, FFmpeg presence
- [x] Load / unload with single-model memory policy and compatibility gating
- [x] Configurable model directory (validated, hot-swapped)
- [x] Verified: registry tests, compatibility tests, live `/api/models`

## Phase 3 — Real AI integration

- [x] ACE-Step 1.5 adapter on the official `acestep` API
      (`AceStepHandler`, `LLMHandler`, `GenerationParams`, `generate_music`),
      covering text2music, lyrics, instrumental, cover, repaint, complete/base tasks
- [x] HeartMuLa adapter on the official `heartlib` pipeline (lyrics + tags files)
- [x] YuE2 adapter on the official `yue2` pipeline with licence disclosure
- [x] MusicGen / MusicGen-Melody adapter via Transformers, real token-level
      progress through a generation stopping criterion
- [x] Engine capability validation: unsupported controls are rejected, never dropped
- [x] Verified: MusicGen Small generated and saved real audio on this CPU-only host
      (see "Verified runs" below). ACE-Step/HeartMuLa/YuE2 adapters target
      hardware this machine does not have; they are code-complete and gated by
      runtime + VRAM checks that explain the limitation instead of failing silently.

## Phase 4 — Generation studio

- [x] Six modes (simple, custom, instrumental, continue, variation, cover)
- [x] Prompt/lyrics/genre/mood/instrument/vocal/BPM/key/language/duration controls
- [x] Advanced panel exposing only supported parameters
- [x] Three quality profiles; profile-specific defaults passed to engines
- [x] Async queue, worker thread, ten real job statuses
- [x] WebSocket progress + poll fallback, stage text, indeterminate progress
      when a backend reports none (never a fabricated percentage)
- [x] Cancellation (cooperative; discarded output for non-interruptible backends)
- [x] Per-job log files, error surfacing, memory pre-flight check
- [x] Verified: end-to-end job tests, cancellation test, failure test

## Phase 5 — Music management

- [x] Persistent bottom player: play/pause, prev/next, seek, volume, mute, speed,
      shuffle, repeat, download, waveform, favourite, survives navigation
- [x] Library: search, sort, filter, grid/list, rename, favourite, delete
- [x] Playlists: create, rename, add/remove, reorder, delete (songs preserved)
- [x] Favourites, recently generated, downloads, per-track settings reuse
- [x] Range-request streaming for seeking, attachment downloads, MP3 conversion
- [x] Verified: library/playlist API tests, range streaming test

## Phase 6 — Lyrics and audio tools

- [x] Lyrics Studio: manual writing, sections, save, copy, export, delete
- [x] Optional local LLM (llama.cpp GGUF) generation with clear "not installed"
      state; manual editing works without any LLM
- [x] Audio tools: trim, normalise, convert, concatenate — each writes a new track
- [x] Waveform peaks, procedural artwork, metadata probe, checksums
- [x] Verified: lyrics CRUD/export tests, audio utility tests

## Phase 7 — Finalisation

- [x] `install.bat`, `start.bat`, `stop.bat`, `update.bat`
- [x] `backend/manage.py` (init / verify / doctor / models)
- [x] `tools/install_backend.py` for optional AI runtimes
- [x] README with architecture, licences, hardware guidance, troubleshooting
- [x] Offline verification: HF/Transformers offline env, `local_files_only=True`,
      no network client in engine code, downloader is the sole network path
- [x] Security tests: loopback-only host, custom header, origin check, traversal,
      upload validation
- [x] Verified: 56 backend tests, TypeScript check, production build

## Verified runs

| What | Result |
| --- | --- |
| Backend test suite | 56 passed, 1 skipped (FFmpeg not installed) |
| TypeScript | `tsc --noEmit` clean |
| Frontend build | `vite build` succeeded |
| Real inference | MusicGen Small on CPU: real weights downloaded through the manager (5.4 GB, 29 files, SHA-256 manifest), 3.94 s of audio generated at 32 kHz, WAV 493 KB (RMS 0.217, peak 0.85 — real signal, not silence), stored in `data/music`, listed by `/api/tracks`, streamed with HTTP 200 and an 800-bucket waveform |
| ACE-Step / HeartMuLa / YuE2 | Adapters implemented against the official APIs; not executed here because this host has no CUDA GPU and lacks the multi-GB checkpoints |

## Known limitations

- CPU-only hosts generate slowly; ACE-Step 2B Turbo is the only realistically
  usable audio-quality backend there, and it is still many times slower than a GPU.
- YuE2 requires an NVIDIA GPU with BF16 and ~24 GB VRAM.
- HeartMuLa's official pipeline requires CUDA.
- Model weights are never bundled; a download is always a user action.
- Repositories that ship both `model.safetensors` and `pytorch_model.bin` are
  downloaded in full, so MusicGen Small occupies 5.4 GB on disk.
- The verification run happened while another local LLM held 11.8 GB of RAM
  (about 0.5 GB free), so it used `LOCALSONG_MIN_FREE_RAM_MB=64`; the default
  1 GB pre-flight applies to normal use.
- No cloud inference, accounts, telemetry or upload paths exist by design.
