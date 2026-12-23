"""ACE-Step 1.5 Vocals LoRA: a cappella generator, including Bengali lyrics.

Like the other engine tests, this drives the adapter against stub `acestep`
modules. It proves the LoRA is attached to the 2B Base checkpoint and that the
documented generation parameters are sent; it is not evidence that real weights
produce audio.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from localsong import installer, registry
from localsong.engines import create_engine
from localsong.engines.acestep import AceStepEngine
from localsong.engines.base import EngineContext, EngineError, GenerationRequest
from localsong.paths import build_layout


def _layout(tmp_path: Path):
    return build_layout(tmp_path / "data", tmp_path / "models").ensure()


def _context(tmp_path: Path) -> EngineContext:
    root = tmp_path / "models" / "acestep"
    for name in ("vae", "Qwen3-Embedding-0.6B", "acestep-v15-base", "vocals-lora"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "vocals-lora" / "adapter_config.json").write_text("{}", encoding="utf-8")
    (root / "vocals-lora" / "adapter_model.safetensors").write_bytes(b"stub")
    return EngineContext(
        spec=registry.get_spec("acestep-v15-vocals-lora"),
        family_root=root,
        work_dir=tmp_path / "work",
        layout=_layout(tmp_path),
        device="cpu",
        profile="balanced",
    )


def _install_fake_acestep(monkeypatch):
    """Register minimal stub modules for the official acestep package."""
    handler_instances: list[object] = []
    recorded: dict[str, object] = {}

    class FakeHandler:
        def __init__(self) -> None:
            self.lora_calls: list[tuple[str, object]] = []
            self.init_kwargs: dict[str, object] = {}
            handler_instances.append(self)

        def initialize_service(self, **kwargs):
            self.init_kwargs = kwargs
            return None, True

        def load_lora(self, path):
            self.lora_calls.append(("load", path))
            return "loaded"

        def set_use_lora(self, value):
            self.lora_calls.append(("use", value))

        def set_lora_scale(self, value):
            self.lora_calls.append(("scale", value))

        def get_lora_status(self):
            return {"loaded": True, "active": True, "scale": 1.0}

    class FakeLLMHandler:
        def initialize(self, **kwargs):
            return None, True

    class FakeParams:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            recorded["params"] = kwargs

    class FakeConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def fake_generate_music(dit, llm, params, config, save_dir, progress=None):
        out_dir = Path(save_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        audio = out_dir / "vocals.wav"
        audio.write_bytes(b"RIFF0000WAVE")
        return SimpleNamespace(
            success=True,
            audios=[
                {
                    "path": str(audio),
                    "sample_rate": 48000,
                    "params": {"seed": params.kwargs.get("seed", 0)},
                }
            ],
            extra_outputs={},
        )

    acestep = types.ModuleType("acestep")
    handler = types.ModuleType("acestep.handler")
    handler.AceStepHandler = FakeHandler
    inference = types.ModuleType("acestep.inference")
    inference.GenerationParams = FakeParams
    inference.GenerationConfig = FakeConfig
    inference.generate_music = fake_generate_music
    llm = types.ModuleType("acestep.llm_inference")
    llm.LLMHandler = FakeLLMHandler
    for name, module in {
        "acestep": acestep,
        "acestep.handler": handler,
        "acestep.inference": inference,
        "acestep.llm_inference": llm,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)
    return handler_instances, recorded


def _loaded_engine(tmp_path: Path, monkeypatch):
    handler_instances, recorded = _install_fake_acestep(monkeypatch)
    engine = create_engine(_context(tmp_path))
    assert isinstance(engine, AceStepEngine)
    engine.require_runtime = lambda: None  # type: ignore[method-assign]
    engine.load()
    return engine, handler_instances[0], recorded


def test_vocals_lora_entry_targets_base_and_adapter() -> None:
    spec = registry.get_spec("acestep-v15-vocals-lora")

    assert spec.engine == "acestep"
    assert spec.base_checkpoint == "acestep-v15-base"
    assert spec.lora_folder == "vocals-lora"
    assert spec.supports("lyrics") and spec.supports("vocals") and spec.supports("multilingual")
    assert "Bengali" in spec.description
    repos = {component.repo_id for component in spec.components}
    assert {"ACE-Music/acestep-v15-base", "TTS-AGI/acestep-vocals-lora"} <= repos
    listed = sum(component.size_gb for component in spec.components)
    assert listed == pytest.approx(spec.approx_size_gb, abs=0.15)
    assert registry.adapter_available(spec)


def test_installer_adds_peft_for_the_vocals_lora(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(installer, "THIRD_PARTY", tmp_path / "third_party")
    monkeypatch.setattr(installer, "module_present", lambda name: True)

    steps = installer.plan("acestep")
    joined = [" ".join(step.argv) for step in steps if isinstance(step, installer.Command)]

    assert any("peft>=0.18.0" in line for line in joined)


def test_vocals_lora_loads_base_and_generates_bengali(tmp_path: Path, monkeypatch) -> None:
    engine, handler, recorded = _loaded_engine(tmp_path, monkeypatch)

    assert handler.init_kwargs["config_path"] == "acestep-v15-base"
    assert handler.lora_calls[0][0] == "load"
    assert Path(handler.lora_calls[0][1]).name == "vocals-lora"
    assert ("use", True) in handler.lora_calls
    assert ("scale", 1.0) in handler.lora_calls

    output = engine.generate(
        GenerationRequest(
            lyrics="আমার সোনার বাংলা\nআমি তোমায় ভালোবাসি",
            language="bn",
            duration=30,
            seed=123,
        )
    )

    params = recorded["params"]
    assert params["vocal_language"] == "bn"
    assert params["dcw_enabled"] is False
    assert params["thinking"] is True
    assert params["use_cot_metas"] is True
    assert params["use_cot_caption"] is False
    assert params["use_cot_language"] is False
    assert params["inference_steps"] == 50
    assert params["guidance_scale"] == 7.0
    assert params["lm_temperature"] == 0.85
    assert params["lyrics"].startswith("আমার সোনার বাংলা")
    assert params["caption"] == "A solo singer performs unaccompanied, close and dry."
    assert output.primary.read_bytes().startswith(b"RIFF")
    assert output.sample_rate == 48000


def test_vocals_lora_reports_missing_adapter_files(tmp_path: Path, monkeypatch) -> None:
    handler_instances, _ = _install_fake_acestep(monkeypatch)
    ctx = _context(tmp_path)
    (Path(ctx.family_root) / "vocals-lora" / "adapter_model.safetensors").unlink()
    engine = create_engine(ctx)
    engine.require_runtime = lambda: None  # type: ignore[method-assign]

    with pytest.raises(EngineError) as caught:
        engine.load()
    assert "adapter_model.safetensors" in str(caught.value)
    assert handler_instances == []


def test_vocals_lora_requires_lyrics(tmp_path: Path, monkeypatch) -> None:
    engine, _, _ = _loaded_engine(tmp_path, monkeypatch)

    with pytest.raises(EngineError) as caught:
        engine.generate(GenerationRequest(prompt="solo female voice", language="bn"))
    assert "needs lyrics" in str(caught.value)
