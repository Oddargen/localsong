"""The `*.cpp` GGML runtimes: install recipes, discovery, and the adapters.

The engines are exercised against stub `audiocpp_cli` / `sa3-generate`
executables that write a placeholder WAV, which proves the command line and the
output handling. It is not evidence that a real GGUF set generates audio: that
needs the native runtime and several gigabytes of weights.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from localsong import installer, registry
from localsong.engines import create_engine
from localsong.engines.audiocpp import AceMusicEngine, MiniMaxMusic3Engine, MossSoundEffectEngine
from localsong.engines.base import EngineContext, EngineError, GenerationRequest, RuntimeMissing
from localsong.engines import native
from localsong.engines.native import clear_cache, find_binaries
from localsong.engines.sa3 import StableAudioGGUFEngine
from localsong.paths import build_layout


@pytest.fixture(autouse=True)
def isolated_runtimes(tmp_path: Path, monkeypatch):
    """Never let a runtime installed on this machine decide a test's outcome."""
    for name in ("LOCALSONG_AUDIOCPP", "LOCALSONG_SA3_CPP", "LOCALSONG_ACESTEP_CPP"):
        monkeypatch.setenv(name, "")
    monkeypatch.setattr(native, "THIRD_PARTY", tmp_path / "third_party")
    monkeypatch.setattr(native.shutil, "which", lambda name: None)
    clear_cache()
    yield
    clear_cache()


# -- catalogue ---------------------------------------------------------------


def test_gguf_entries_now_use_their_native_runtime() -> None:
    minimax = registry.get_spec("minimax-music3-gguf-q8")
    stable = registry.get_spec("stable-audio-3-small-music-gguf-q8")

    assert minimax.engine == "minimax_gguf"
    assert minimax.runtime_binaries == ("audiocpp_cli",)
    assert minimax.runtime_env == "LOCALSONG_AUDIOCPP"
    assert minimax.runtime_label == "audio.cpp"

    assert stable.engine == "stable_audio_gguf"
    assert stable.runtime_binaries == ("sa3-generate",)
    assert stable.runtime_env == "LOCALSONG_SA3_CPP"
    assert stable.runtime_label == "sa3.cpp"

    assert registry.adapter_available(minimax)
    assert registry.adapter_available(stable)

    ace_music = registry.get_spec("ace-music-v1-flash-gguf-q8")
    assert ace_music.engine == "ace_music_gguf"
    assert ace_music.runtime_binaries == ("audiocpp_cli",)
    assert ace_music.runtime_env == "LOCALSONG_AUDIOCPP"
    assert ace_music.runtime_label == "audio.cpp"
    assert registry.adapter_available(ace_music)

    moss = registry.get_spec("moss-soundeffect-v2-gguf-q8")
    assert moss.engine == "moss_soundeffect_gguf"
    assert moss.runtime_binaries == ("audiocpp_cli",)
    assert moss.runtime_env == "LOCALSONG_AUDIOCPP"
    assert moss.runtime_label == "audio.cpp"
    assert registry.adapter_available(moss)


def test_gguf_entries_name_the_recipe_that_installs_the_runtime() -> None:
    assert installer.recipe_for_spec(registry.get_spec("minimax-music3-gguf-q8")) == "audiocpp"
    assert (
        installer.recipe_for_spec(registry.get_spec("ace-music-v1-flash-gguf-q8"))
        == "audiocpp"
    )
    assert (
        installer.recipe_for_spec(registry.get_spec("ace-music-v1-flash-gguf-q4"))
        == "audiocpp"
    )
    assert (
        installer.recipe_for_spec(registry.get_spec("moss-soundeffect-v2-gguf-q8"))
        == "audiocpp"
    )
    assert (
        installer.recipe_for_spec(registry.get_spec("moss-soundeffect-v2-gguf-bf16"))
        == "audiocpp"
    )
    assert (
        installer.recipe_for_spec(registry.get_spec("stable-audio-3-small-music-gguf-q8"))
        == "sa3_cpp"
    )
    assert installer.recipe_for_spec(registry.get_spec("acestep-gguf-turbo-q8")) == "acestep_cpp"


def test_gguf_entry_sizes_match_their_components() -> None:
    for model_id in (
        "minimax-music3-gguf-q8",
        "ace-music-v1-flash-gguf-q8",
        "ace-music-v1-flash-gguf-q4",
        "moss-soundeffect-v2-gguf-q8",
        "moss-soundeffect-v2-gguf-bf16",
        "stable-audio-3-small-music-gguf-q8",
    ):
        spec = registry.get_spec(model_id)
        listed = sum(component.size_gb for component in spec.components)
        assert listed == pytest.approx(spec.approx_size_gb, abs=0.15), model_id
        for component in spec.components:
            assert component.patterns
            assert component.provides


def test_stable_audio_set_includes_the_shared_text_encoder() -> None:
    spec = registry.get_spec("stable-audio-3-small-music-gguf-q8")
    repos = {component.repo_id for component in spec.components}

    assert "thepatch/stable-audio-3-small-music-GGUF" in repos
    assert "thepatch/t5gemma-b-b-ul2-GGUF" in repos
    provided = {name for component in spec.components for name in component.provides}
    assert "stable-audio-3-small-music-conditioner-v1.0-F32.gguf" in provided
    assert "t5gemma-b-b-ul2-v1.0-vocab.gguf" in provided


# -- recipes -----------------------------------------------------------------


def test_native_recipes_are_listed_and_report_missing_binaries(tmp_path: Path) -> None:
    layout = build_layout(tmp_path / "data", tmp_path / "models").ensure()
    rows = {row["backend"]: row for row in installer.InstallManager(layout).runtimes()}

    assert rows["audiocpp"]["native"] is True
    assert rows["audiocpp"]["env"] == "LOCALSONG_AUDIOCPP"
    assert rows["sa3_cpp"]["native"] is True
    assert rows["acestep_cpp"]["native"] is True
    # No binary anywhere on this machine's path in the test run.
    assert rows["audiocpp"]["installed"] is False


def test_prebuilt_release_is_preferred_over_a_source_build(monkeypatch) -> None:
    monkeypatch.setattr(
        installer,
        "latest_asset",
        lambda repo, patterns: ("audio-v9-bin-windows-x64-cpu.zip", "https://example.invalid/a.zip"),
    )

    steps = installer.plan("audiocpp")

    assert len(steps) == 1
    assert isinstance(steps[0], installer.Download)
    assert steps[0].url == "https://example.invalid/a.zip"
    assert steps[0].dest == installer.THIRD_PARTY / "audio.cpp"


def test_source_build_is_planned_when_no_release_asset_matches(monkeypatch) -> None:
    monkeypatch.setattr(installer, "latest_asset", lambda repo, patterns: None)
    monkeypatch.setattr(
        installer.shutil,
        "which",
        lambda name: f"/usr/bin/{name}" if name in {"git", "cmake"} else None,
    )

    steps = installer.plan("audiocpp")

    assert all(isinstance(step, installer.Command) for step in steps)
    joined = [" ".join(step.argv) for step in steps]
    assert "git clone --recurse-submodules" in joined[0]
    assert any("cmake -S" in line for line in joined)
    assert any("--target audiocpp_cli" in line for line in joined)


def test_missing_cmake_is_reported_instead_of_failing_later(monkeypatch) -> None:
    monkeypatch.setattr(installer, "latest_asset", lambda repo, patterns: None)
    monkeypatch.setattr(installer.shutil, "which", lambda name: None)

    with pytest.raises(installer.InstallUnavailable) as caught:
        installer.plan("audiocpp")
    assert "CMake" in str(caught.value)


def test_binaries_are_found_inside_an_unpacked_release(tmp_path: Path) -> None:
    nested = tmp_path / "audio.cpp" / "bin"
    nested.mkdir(parents=True)
    (nested / "audiocpp_cli").write_text("stub", encoding="utf-8")

    found = find_binaries("LOCALSONG_AUDIOCPP", ("audiocpp_cli",), tmp_path / "audio.cpp")

    assert found["audiocpp_cli"] == nested / "audiocpp_cli"


# -- MiniMax Music 3 on audio.cpp -------------------------------------------


def _layout(tmp_path: Path):
    return build_layout(tmp_path / "data", tmp_path / "models").ensure()


def _minimax_context(tmp_path: Path) -> EngineContext:
    root = tmp_path / "models" / "minimax"
    root.mkdir(parents=True, exist_ok=True)
    for name in (
        "language_model_q8_0.gguf",
        "transformer_q8_0.gguf",
        "rvq_depth_decoder_q8_0.gguf",
        "condition_encoder.gguf",
        "vocoder.gguf",
        "config.json",
    ):
        (root / name).write_bytes(b"stub")
    (root / "config").mkdir(exist_ok=True)
    for name in (
        "language_model.json",
        "rvq_depth_decoder.json",
        "condition_encoder.json",
        "transformer.json",
        "vocoder.json",
    ):
        (root / "config" / name).write_bytes(b"{}")
    (root / "tokenizer").mkdir(exist_ok=True)
    (root / "tokenizer" / "tokenizer.json").write_bytes(b"{}")
    (root / "tokenizer" / "tokenizer_config.json").write_bytes(b"{}")
    return EngineContext(
        spec=registry.get_spec("minimax-music3-gguf-q8"),
        family_root=root,
        work_dir=tmp_path / "work",
        layout=_layout(tmp_path),
        device="cpu",
        profile="balanced",
    )


def _stub_binary(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / "runtime"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("stub", encoding="utf-8")
    return folder


def test_minimax_engine_requires_the_runtime(tmp_path: Path) -> None:
    engine = create_engine(_minimax_context(tmp_path))

    assert isinstance(engine, MiniMaxMusic3Engine)
    ok, reason = engine.runtime_available()
    assert not ok
    assert "audio.cpp" in reason
    with pytest.raises(RuntimeMissing):
        engine.load()


def test_minimax_engine_builds_the_documented_cli(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    engine = create_engine(_minimax_context(tmp_path))
    engine.load()

    calls: list[list[str]] = []

    def fake_run(argv: list[str], timeout: float) -> str:
        calls.append([str(part) for part in argv])
        Path(argv[argv.index("--out") + 1]).write_bytes(b"RIFF0000WAVE")
        return ""

    engine._run = fake_run  # type: ignore[assignment]

    output = engine.generate(
        GenerationRequest(
            prompt="bright synth pop",
            genres=["synth pop"],
            lyrics="[verse]\ncity lights",
            duration=45,
        )
    )

    argv = calls[0]
    assert argv[1:3] == ["--task", "gen"]
    assert argv[argv.index("--family") + 1] == "minimax_music3"
    assert argv[argv.index("--model") + 1] == str(engine.root)
    assert argv[argv.index("--backend") + 1] == "cpu"
    assert "lyrics=[verse]\ncity lights" in argv
    assert "duration_sec=45" in argv
    assert output.primary.read_bytes().startswith(b"RIFF")
    assert output.extra["components"]["language_model"] == "language_model_q8_0.gguf"


def test_minimax_engine_reports_missing_config_and_tokenizer(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    ctx = _minimax_context(tmp_path)
    (Path(ctx.family_root) / "tokenizer" / "tokenizer_config.json").unlink()
    engine = create_engine(ctx)

    with pytest.raises(EngineError) as caught:
        engine.load()
    assert "tokenizer_config.json" in str(caught.value)


def test_minimax_engine_reports_an_incomplete_package(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    ctx = _minimax_context(tmp_path)
    for path in Path(ctx.family_root).glob("*.gguf"):
        path.unlink()
    engine = create_engine(ctx)

    with pytest.raises(EngineError) as caught:
        engine.load()
    assert "incomplete" in str(caught.value)


def test_native_runner_streams_output_instead_of_blocking_the_pipe(tmp_path: Path) -> None:
    """Large runtime logs must not deadlock the child on a full pipe."""
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    try:
        engine = create_engine(_minimax_context(tmp_path))
        script = (
            "import sys\n"
            "for i in range(12000):\n"
            "    print('progress line %06d ' % i + 'x' * 60)\n"
            "sys.stderr.write('runtime finished\\n')\n"
        )
        output = engine._run([sys.executable, "-c", script], timeout=30)
    finally:
        clear_cache()
        monkeypatch.undo()

    assert output.count("progress line") == 12000
    assert "runtime finished" in output


def test_native_runner_accepts_path_arguments(tmp_path: Path) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    try:
        engine = create_engine(_minimax_context(tmp_path))
        output = engine._run([Path(sys.executable), "-c", "print('path args ok')"], timeout=30)
    finally:
        clear_cache()
        monkeypatch.undo()

    assert "path args ok" in output


def test_native_runner_reports_the_child_stderr_on_failure(tmp_path: Path) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    try:
        engine = create_engine(_minimax_context(tmp_path))
        script = "import sys; sys.stderr.write('model file is corrupt\\n'); sys.exit(3)"
        with pytest.raises(EngineError) as caught:
            engine._run([sys.executable, "-c", script], timeout=30)
    finally:
        clear_cache()
        monkeypatch.undo()

    assert "exit 3" in str(caught.value)
    assert "model file is corrupt" in str(caught.value)


# -- ACE Music V1 Flash on audio.cpp ----------------------------------------


def _ace_music_context(tmp_path: Path, profile: str = "balanced") -> EngineContext:
    root = tmp_path / "models" / "ace-music"
    root.mkdir(parents=True, exist_ok=True)
    (root / "ace-music-v1-flash-q8_0.gguf").write_bytes(b"stub")
    return EngineContext(
        spec=registry.get_spec("ace-music-v1-flash-gguf-q8"),
        family_root=root,
        work_dir=tmp_path / "work",
        layout=_layout(tmp_path),
        device="cpu",
        profile=profile,
    )


def test_ace_music_engine_requires_the_runtime_and_the_gguf(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    ctx = _ace_music_context(tmp_path)
    (Path(ctx.family_root) / "ace-music-v1-flash-q8_0.gguf").unlink()
    engine = create_engine(ctx)
    assert isinstance(engine, AceMusicEngine)

    with pytest.raises(EngineError) as caught:
        engine.load()
    assert "ace-music-v1-flash-q8_0.gguf" in str(caught.value)

    monkeypatch.setenv("LOCALSONG_AUDIOCPP", "")
    clear_cache()
    ok, reason = engine.runtime_available()
    assert not ok
    assert "audio.cpp" in reason
    with pytest.raises(RuntimeMissing):
        engine.load()


def test_ace_music_engine_builds_the_documented_cli(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    engine = create_engine(_ace_music_context(tmp_path))
    engine.load()

    calls: list[list[str]] = []

    def fake_run(argv: list[str], timeout: float) -> str:
        calls.append([str(part) for part in argv])
        Path(argv[argv.index("--out") + 1]).write_bytes(b"RIFF0000WAVE")
        return ""

    engine._run = fake_run  # type: ignore[assignment]

    output = engine.generate(
        GenerationRequest(
            prompt="bright synth pop",
            genres=["synth pop"],
            lyrics="[verse]\ncity lights",
            duration=45,
            language="en",
            seed=7,
        )
    )

    argv = calls[0]
    assert argv[1:3] == ["--task", "gen"]
    assert argv[argv.index("--family") + 1] == "ace_music"
    assert argv[argv.index("--model") + 1].endswith("ace-music-v1-flash-q8_0.gguf")
    assert argv[argv.index("--backend") + 1] == "cpu"
    assert argv[argv.index("--text") + 1].startswith("bright synth pop")
    assert "lyrics=[verse]\ncity lights" in argv
    assert "duration_sec=45" in argv
    assert "language=en" in argv
    assert "num_inference_steps=15" in argv
    assert argv[argv.index("--seed") + 1] == "7"
    assert "perf_mode=cuda_perf" in argv
    assert output.sample_rate == 48000
    assert output.extra["model"] == "ace-music-v1-flash-q8_0.gguf"


def test_ace_music_engine_sends_instrumental_language_and_mem_saver(
    tmp_path: Path, monkeypatch
) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    engine = create_engine(_ace_music_context(tmp_path, profile="low_memory"))
    engine.load()

    calls: list[list[str]] = []

    def fake_run(argv: list[str], timeout: float) -> str:
        calls.append([str(part) for part in argv])
        Path(argv[argv.index("--out") + 1]).write_bytes(b"RIFF0000WAVE")
        return ""

    engine._run = fake_run  # type: ignore[assignment]

    engine.generate(GenerationRequest(prompt="piano trio", instrumental=True, duration=30))

    argv = calls[0]
    assert not any(part.startswith("lyrics=") for part in argv)
    assert "language=zxx" in argv
    assert "num_inference_steps=10" in argv
    assert "mem_saver_level=1" in argv
    assert "perf_mode=cuda_perf" not in argv


# -- MOSS-SoundEffect v2 on audio.cpp ----------------------------------------


def _moss_context(tmp_path: Path) -> EngineContext:
    root = tmp_path / "models" / "moss-soundeffect"
    folder = root / "MOSS-SoundEffect-v2-GGUF"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "moss-soundeffect-v2-q8_0.gguf").write_bytes(b"stub")
    return EngineContext(
        spec=registry.get_spec("moss-soundeffect-v2-gguf-q8"),
        family_root=root,
        work_dir=tmp_path / "work",
        layout=_layout(tmp_path),
        device="cpu",
        profile="balanced",
    )


def test_moss_engine_requires_the_runtime_and_the_gguf(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    ctx = _moss_context(tmp_path)
    (Path(ctx.family_root) / "MOSS-SoundEffect-v2-GGUF" / "moss-soundeffect-v2-q8_0.gguf").unlink()
    engine = create_engine(ctx)
    assert isinstance(engine, MossSoundEffectEngine)

    with pytest.raises(EngineError) as caught:
        engine.load()
    assert "moss-soundeffect-v2-q8_0.gguf" in str(caught.value)

    monkeypatch.setenv("LOCALSONG_AUDIOCPP", "")
    clear_cache()
    ok, reason = engine.runtime_available()
    assert not ok
    assert "audio.cpp" in reason
    with pytest.raises(RuntimeMissing):
        engine.load()


def test_moss_engine_builds_the_documented_cli(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "audiocpp_cli")
    monkeypatch.setenv("LOCALSONG_AUDIOCPP", str(folder))
    clear_cache()
    engine = create_engine(_moss_context(tmp_path))
    engine.load()

    calls: list[list[str]] = []

    def fake_run(argv: list[str], timeout: float) -> str:
        calls.append([str(part) for part in argv])
        Path(argv[argv.index("--out") + 1]).write_bytes(b"RIFF0000WAVE")
        return ""

    engine._run = fake_run  # type: ignore[assignment]

    output = engine.generate(
        GenerationRequest(
            prompt="Steady rain on a wooden roof, distant thunder",
            duration=12.5,
            steps=50,
            guidance_scale=3.5,
            seed=9,
            instrumental=True,
        )
    )

    argv = calls[0]
    assert argv[1:3] == ["--task", "gen"]
    assert argv[argv.index("--family") + 1] == "moss_soundeffect"
    assert argv[argv.index("--model") + 1].endswith("moss-soundeffect-v2-q8_0.gguf")
    assert argv[argv.index("--backend") + 1] == "cpu"
    assert argv[argv.index("--text") + 1].startswith("Steady rain on a wooden roof")
    assert "duration_sec=12.5" in argv
    assert "num_steps=50" in argv
    assert "guidance_scale=3.5" in argv
    assert "seed=9" in argv
    assert output.sample_rate == 48000
    assert output.extra["model"] == "moss-soundeffect-v2-q8_0.gguf"

    calls.clear()
    engine.generate(GenerationRequest(prompt="dog barking", duration=60, instrumental=True))
    assert "duration_sec=30" in calls[0]
    assert "num_steps=100" in calls[0]


# -- Stable Audio 3 on sa3.cpp ----------------------------------------------


def _sa3_context(tmp_path: Path) -> EngineContext:
    root = tmp_path / "models" / "stable-audio-3"
    root.mkdir(parents=True, exist_ok=True)
    for name in (
        "stable-audio-3-small-music-dit-0.5B-v1.0-Q8_0.gguf",
        "stable-audio-3-small-music-same-s-v1.0-Q8_0.gguf",
        "stable-audio-3-small-music-conditioner-v1.0-F32.gguf",
        "t5gemma-b-b-ul2-encoder-0.3B-v1.0-F16.gguf",
        "t5gemma-b-b-ul2-v1.0-vocab.gguf",
    ):
        (root / name).write_bytes(b"stub")
    return EngineContext(
        spec=registry.get_spec("stable-audio-3-small-music-gguf-q8"),
        family_root=root,
        work_dir=tmp_path / "work",
        layout=_layout(tmp_path),
        device="cpu",
        profile="balanced",
    )


def test_sa3_engine_passes_every_component_explicitly(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "sa3-generate")
    monkeypatch.setenv("LOCALSONG_SA3_CPP", str(folder))
    clear_cache()
    engine = create_engine(_sa3_context(tmp_path))
    assert isinstance(engine, StableAudioGGUFEngine)
    engine.load()

    calls: list[list[str]] = []

    def fake_run(argv: list[str], timeout: float) -> str:
        calls.append([str(part) for part in argv])
        Path(argv[argv.index("--out") + 1]).write_bytes(b"RIFF0000WAVE")
        return ""

    engine._run = fake_run  # type: ignore[assignment]

    output = engine.generate(
        GenerationRequest(prompt="warm ambient piano", instrumental=True, duration=25)
    )

    argv = calls[0]
    for flag in ("--dit", "--same", "--cond", "--t5", "--tok"):
        assert flag in argv, flag
        assert Path(argv[argv.index(flag) + 1]).is_file(), flag
    assert argv[argv.index("--duration") + 1] == "25"
    assert argv[argv.index("--prompt") + 1].startswith("warm ambient piano")
    assert output.sample_rate == 44100


def test_sa3_engine_names_the_missing_component(tmp_path: Path, monkeypatch) -> None:
    folder = _stub_binary(tmp_path, "sa3-generate")
    monkeypatch.setenv("LOCALSONG_SA3_CPP", str(folder))
    clear_cache()
    ctx = _sa3_context(tmp_path)
    (Path(ctx.family_root) / "t5gemma-b-b-ul2-v1.0-vocab.gguf").unlink()
    engine = create_engine(ctx)

    with pytest.raises(EngineError) as caught:
        engine.load()
    assert "tokenizer" in str(caught.value)

