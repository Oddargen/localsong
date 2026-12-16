"""GGUF support: container parsing, catalogue entries and the acestep.cpp adapter.

The adapter is exercised against a stub `ace-lm`/`ace-synth` pair that reproduces
the documented file naming (request.json -> request0.json -> request00.wav).
That proves the orchestration; it is not evidence that a real GGUF set generates
audio, which needs the native runtime and multi-gigabyte weights.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from localsong import registry
from localsong.engines import create_engine, native
from localsong.engines.acestep_gguf import AceStepGGUFEngine
from localsong.engines.base import (
    EngineContext,
    GenerationRequest,
    RuntimeMissing,
)
from localsong.engines.gguf import (
    GGUFError,
    find_acestep_cpp,
    read_gguf,
    role_for,
    scan_directory,
    select_components,
)
from localsong.paths import build_layout


@pytest.fixture(autouse=True)
def isolated_runtimes(tmp_path: Path, monkeypatch):
    """A runtime installed on this machine must not decide a test's outcome."""
    monkeypatch.delenv("LOCALSONG_ACESTEP_CPP", raising=False)
    monkeypatch.setattr(native, "THIRD_PARTY", tmp_path / "third_party")
    monkeypatch.setattr(native.shutil, "which", lambda name: None)
    native.clear_cache()
    yield
    native.clear_cache()


def _string(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def write_gguf(path: Path, arch: str = "acestep", tensor_type: int = 8) -> Path:
    """Minimal valid GGUF v3 file: one metadata pair, one 4x4 tensor."""
    body = struct.pack("<I", 0x46554747)
    body += struct.pack("<I", 3)
    body += struct.pack("<Q", 1)  # tensors
    body += struct.pack("<Q", 2)  # metadata pairs
    body += _string("general.architecture") + struct.pack("<I", 8) + _string(arch)
    body += _string("general.alignment") + struct.pack("<I", 4) + struct.pack("<I", 32)
    body += _string("blk.0.weight")
    body += struct.pack("<I", 2)
    body += struct.pack("<Q", 4) + struct.pack("<Q", 4)
    body += struct.pack("<I", tensor_type)
    body += struct.pack("<Q", 0)
    path.write_bytes(body)
    return path


def test_read_gguf_reports_header_and_quantisation(tmp_path: Path) -> None:
    path = write_gguf(tmp_path / "acestep-v15-turbo-Q8_0.gguf")
    info = read_gguf(path)

    assert info.version == 3
    assert info.tensor_count == 1
    assert info.architecture == "acestep"
    assert info.quant == "Q8_0"
    assert info.role == "dit"
    assert info.size_bytes == path.stat().st_size


def test_read_gguf_rejects_non_gguf(tmp_path: Path) -> None:
    bogus = tmp_path / "model.gguf"
    bogus.write_bytes(b"this is not a gguf file at all")

    with pytest.raises(GGUFError):
        read_gguf(bogus)


@pytest.mark.parametrize(
    ("filename", "role"),
    [
        ("acestep-5Hz-lm-4B-Q8_0.gguf", "lm"),
        ("acestep-5Hz-lm-0.6B-BF16.gguf", "lm"),
        ("Qwen3-Embedding-0.6B-Q8_0.gguf", "embedding"),
        ("vae-BF16.gguf", "vae"),
        ("acestep-v15-turbo-Q8_0.gguf", "dit"),
        ("acestep-v15-xl-sft-Q4_K_M.gguf", "dit"),
        ("mystery.bin.gguf", "unknown"),
    ],
)
def test_role_inference(filename: str, role: str) -> None:
    assert role_for(filename) == role


def test_select_components_prefers_smallest_quant(tmp_path: Path) -> None:
    write_gguf(tmp_path / "acestep-v15-turbo-Q4_K_M.gguf")
    large = write_gguf(tmp_path / "acestep-v15-turbo-BF16.gguf")
    # Trailing padding keeps the header valid but makes the BF16 file bigger.
    large.write_bytes(large.read_bytes() + b"\0" * 4096)

    files = scan_directory(tmp_path)
    chosen = select_components(files)

    assert chosen["dit"].path.name == "acestep-v15-turbo-Q4_K_M.gguf"


def test_catalogue_entries_are_gguf_sets() -> None:
    spec = registry.get_spec("acestep-gguf-turbo-q8")

    assert spec.family == "acestep_gguf"
    assert spec.engine == "acestep_gguf"
    assert spec.runtime_binaries == ("ace-lm", "ace-synth")
    assert registry.FAMILY_LABELS["acestep_gguf"] == "ACE-Step 1.5 GGUF"
    assert all(component.patterns for component in spec.components)
    provided = {name for component in spec.components for name in component.provides}
    assert provided == {
        "Qwen3-Embedding-0.6B-Q8_0.gguf",
        "acestep-5Hz-lm-1.7B-Q8_0.gguf",
        "acestep-v15-turbo-Q8_0.gguf",
        "vae-BF16.gguf",
    }
    listed = sum(component.size_gb for component in spec.components)
    assert listed == pytest.approx(spec.approx_size_gb, abs=0.15)


def test_binaries_are_found_from_the_env_var(tmp_path: Path, monkeypatch) -> None:
    build = tmp_path / "acestep.cpp" / "build"
    build.mkdir(parents=True)
    (build / "ace-lm").write_text("stub")
    (build / "ace-synth").write_text("stub")
    monkeypatch.setenv("LOCALSONG_ACESTEP_CPP", str(tmp_path / "acestep.cpp"))

    found = find_acestep_cpp(("ace-lm", "ace-synth"), tmp_path / "elsewhere")

    assert found["ace-lm"].name in {"ace-lm", "ace-lm.exe"}
    assert found["ace-synth"].name in {"ace-synth", "ace-synth.exe"}


def _gguf_set(models: Path) -> Path:
    root = models / "acestep-gguf"
    root.mkdir(parents=True)
    for name in (
        "Qwen3-Embedding-0.6B-Q8_0.gguf",
        "acestep-5Hz-lm-1.7B-Q8_0.gguf",
        "acestep-v15-turbo-Q8_0.gguf",
        "vae-BF16.gguf",
    ):
        write_gguf(root / name)
    return root


def _stub_runtime(tmp_path: Path) -> Path:
    """Create the executable names the adapter looks for (never executed)."""
    build = tmp_path / "acestep.cpp" / "build"
    build.mkdir(parents=True, exist_ok=True)
    for name in ("ace-lm", "ace-synth"):
        (build / name).write_text("stub", encoding="utf-8")
    return tmp_path / "acestep.cpp"


def _context(tmp_path: Path, models: Path) -> EngineContext:
    layout = build_layout(tmp_path / "data", models).ensure()
    return EngineContext(
        spec=registry.get_spec("acestep-gguf-turbo-q8"),
        family_root=models / "acestep-gguf",
        work_dir=tmp_path / "work",
        layout=layout,
        device="cpu",
        profile="balanced",
    )


def test_engine_requires_the_native_runtime(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("LOCALSONG_ACESTEP_CPP", raising=False)
    models = tmp_path / "models"
    _gguf_set(models)
    engine = create_engine(_context(tmp_path, models))

    assert isinstance(engine, AceStepGGUFEngine)
    ok, reason = engine.runtime_available()
    assert not ok
    assert "acestep.cpp" in reason
    with pytest.raises(RuntimeMissing):
        engine.load()


def test_engine_maps_control_to_the_upstream_request(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALSONG_ACESTEP_CPP", str(_stub_runtime(tmp_path)))
    models = tmp_path / "models"
    _gguf_set(models)
    engine = create_engine(_context(tmp_path, models))
    engine.load()

    payload = engine.request_payload(
        GenerationRequest(
            prompt="mellow city pop",
            genres=["city pop"],
            duration=45,
            bpm=104,
            instrumental=True,
            batch_size=2,
        )
    )

    assert payload["caption"].startswith("mellow city pop")
    assert payload["lyrics"] == "[Instrumental]"
    assert payload["duration"] == 45
    assert payload["bpm"] == 104
    assert payload["lm_batch_size"] == 2
    assert payload["output_format"] == "wav16"
    assert payload["synth_model"] == "acestep-v15-turbo-Q8_0.gguf"
    assert payload["lm_model"] == "acestep-5Hz-lm-1.7B-Q8_0.gguf"


def test_generate_runs_both_clis_and_returns_the_audio(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCALSONG_ACESTEP_CPP", str(_stub_runtime(tmp_path)))
    models = tmp_path / "models"
    _gguf_set(models)
    engine = create_engine(_context(tmp_path, models))
    engine.load()

    calls: list[list[str]] = []

    def fake_run(argv: list[str], timeout: float) -> None:
        calls.append([str(part) for part in argv])
        request = Path(argv[argv.index("--request") + 1])
        job = request.parent
        if Path(argv[0]).name.startswith("ace-lm"):
            (job / "request0.json").write_text(request.read_text(), encoding="utf-8")
        else:
            (job / "request00.wav").write_bytes(b"RIFF0000WAVEstub")

    engine._run = fake_run  # type: ignore[assignment]
    source = tmp_path / "voice.wav"
    source.write_bytes(b"RIFF")

    output = engine.generate(
        GenerationRequest(
            mode="cover",
            prompt="acoustic cover",
            lyrics="[Verse]\nhold the line",
            duration=20,
            source_audio=source,
        )
    )

    assert len(calls) == 2
    assert calls[0][0].endswith("ace-lm")
    assert calls[1][0].endswith("ace-synth")
    assert "--src-audio" in calls[1]
    assert Path(calls[1][calls[1].index("--src-audio") + 1]) == source
    assert output.primary.name == "request00.wav"
    assert output.sample_rate == 48000
    assert output.extra["payload"]["task_type"] == "cover"
    assert output.extra["payload"]["lyrics"].startswith("[Verse]")
    assert json.loads(Path(output.extra["request"]).read_text())["caption"].startswith(
        "acoustic cover"
    )
