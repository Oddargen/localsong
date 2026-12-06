"""Static catalogue of supported checkpoints.

Every entry here has been checked against the upstream project: repository id,
what the checkpoint can actually do, its licence and its real hardware appetite.
The engine adapters (`localsong.engines`) only implement families listed here.

Sizes are approximate download weights and are shown to the user before a
download so nobody starts a 30 GB transfer by accident.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Capability = Literal[
    "text2music",
    "lyrics",
    "vocals",
    "instrumental",
    "continuation",
    "repaint",
    "cover",
    "variation",
    "melody",
    "structure",
    "multilingual",
    "genre_control",
    "bpm",
    "key",
    "duration_control",
    "batch",
    "quantization",
    "stems",
]

# Controls the studio may show. Anything not in a model's capability list is
# disabled in the UI and rejected by the API.
CONTROL_CAPABILITIES: dict[str, Capability] = {
    "lyrics": "lyrics",
    "bpm": "bpm",
    "key_scale": "key",
    "duration": "duration_control",
    "vocal_gender": "vocals",
    "continuation": "continuation",
    "repaint": "repaint",
    "cover": "cover",
    "variation": "variation",
    "melody": "melody",
    "batch": "batch",
    "quantize": "quantization",
}


@dataclass(frozen=True)
class Component:
    """One Hugging Face repository that must exist locally."""

    repo_id: str
    folder: str  # "." unpacks into the family root (shared checkpoints folder)
    size_gb: float
    label: str
    optional: bool = False
    # Sub-paths that must exist for this component to count as installed.
    # Needed for components that unpack into a shared folder.
    provides: tuple[str, ...] = ()
    # True = keep it in the Hugging Face cache, for libraries that resolve
    # models by repository id internally (YuE2).
    cache: bool = False
    # Restrict the download to these repo paths. GGUF repos ship every quant
    # of every component (tens of GB), so a component here names its files.
    patterns: tuple[str, ...] = ()


@dataclass(frozen=True)
class ModelSpec:
    id: str
    display_name: str
    family: str
    engine: str
    description: str
    repo_id: str
    approx_size_gb: float
    license: str
    license_url: str
    capabilities: tuple[Capability, ...]
    min_ram_gb: float
    min_vram_gb: float
    cpu_supported: bool
    required_package: str
    runtime_modules: tuple[str, ...]
    components: tuple[Component, ...] = field(default_factory=tuple)
    recommended_vram_gb: float = 0.0
    supports_quantization: bool = False
    quality_rank: int = 50
    license_note: str = ""
    notes: str = ""
    tasks: tuple[str, ...] = ("text2music",)
    hf_gated: bool = False
    # Native executables this family needs instead of importable packages
    # (GGUF checkpoints run on acestep.cpp, not PyTorch).
    runtime_binaries: tuple[str, ...] = ()

    @property
    def family_label(self) -> str:
        return FAMILY_LABELS.get(self.family, self.family)

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities


FAMILY_LABELS = {
    "acestep": "ACE-Step 1.5",
    "acestep_gguf": "ACE-Step 1.5 GGUF",
    "heartmula": "HeartMuLa",
    "yue": "YuE2",
    "musicgen": "MusicGen",
}

FAMILY_NOTES = {
    "acestep": (
        "Official ACE-Step 1.5 pipeline (DiT + 5Hz language model). Best all-round "
        "choice: full songs, vocals, repaint, cover and continuation."
    ),
    "acestep_gguf": (
        "The same ACE-Step 1.5 models as GGUF quantised weights, executed by the "
        "acestep.cpp GGML runtime on CPU, CUDA, Metal or Vulkan. Much lower memory "
        "than the PyTorch build; needs a local acestep.cpp build."
    ),
    "heartmula": (
        "HeartMuLa OSS, a lyrics-conditioned full-song model with multilingual vocals. "
        "Needs HeartCodec plus the MuLa checkpoint."
    ),
    "yue": (
        "YuE2 produces 48 kHz stereo songs from lyrics and a style prompt. Weights are "
        "CC BY-NC 4.0: non-commercial use only unless you obtain a commercial licence."
    ),
    "musicgen": (
        "Meta MusicGen / MusicGen-Melody. Instrumental only - it does not sing lyrics. "
        "Weights are CC BY-NC 4.0."
    ),
}

ACE_CORE = "ACE-Music/Ace-Step1.5"

ACE_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="acestep-v15-xl-sft",
        display_name="ACE-Step 1.5 XL SFT (4B)",
        family="acestep",
        engine="acestep",
        description=(
            "Highest-fidelity ACE-Step checkpoint: 4B DiT fine-tuned with supervised "
            "training, 50 diffusion steps with guidance. Recommended quality option when "
            "a 12 GB+ GPU is available."
        ),
        repo_id="ACE-Music/acestep-v15-xl-sft",
        approx_size_gb=28.0,
        license="MIT",
        license_url="https://github.com/ace-step/ACE-Step-1.5/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "continuation",
            "repaint",
            "cover",
            "variation",
            "multilingual",
            "genre_control",
            "bpm",
            "key",
            "duration_control",
            "quantization",
        ),
        min_ram_gb=24,
        min_vram_gb=12,
        recommended_vram_gb=16,
        cpu_supported=False,
        supports_quantization=True,
        required_package="acestep",
        runtime_modules=("acestep", "torch", "transformers"),
        components=(
            Component(ACE_CORE, ".", 9.4, "Core bundle (VAE, text encoder, LM)", provides=("vae", "Qwen3-Embedding-0.6B")),
            Component("ACE-Music/acestep-v15-xl-sft", "acestep-v15-xl-sft", 18.6, "XL SFT DiT"),
        ),
        quality_rank=100,
        license_note="Code and weights MIT. Confirm the model card for your build.",
        notes="XL needs >=12 GB VRAM; CPU inference is not practical.",
    ),
    ModelSpec(
        id="acestep-v15-xl-turbo",
        display_name="ACE-Step 1.5 XL Turbo (4B)",
        family="acestep",
        engine="acestep",
        description=(
            "4B DiT tuned for 8-step generation: near-SFT fidelity at a fraction of the "
            "sampling cost. The best speed/quality trade-off for 12 GB+ GPUs."
        ),
        repo_id="ACE-Music/acestep-v15-xl-turbo",
        approx_size_gb=28.0,
        license="MIT",
        license_url="https://github.com/ace-step/ACE-Step-1.5/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "continuation",
            "repaint",
            "cover",
            "variation",
            "multilingual",
            "genre_control",
            "bpm",
            "key",
            "duration_control",
            "quantization",
        ),
        min_ram_gb=24,
        min_vram_gb=12,
        recommended_vram_gb=16,
        cpu_supported=False,
        supports_quantization=True,
        required_package="acestep",
        runtime_modules=("acestep", "torch", "transformers"),
        components=(
            Component(ACE_CORE, ".", 9.4, "Core bundle (VAE, text encoder, LM)", provides=("vae", "Qwen3-Embedding-0.6B")),
            Component("ACE-Music/acestep-v15-xl-turbo", "acestep-v15-xl-turbo", 18.6, "XL Turbo DiT"),
        ),
        quality_rank=96,
        license_note="Code and weights MIT.",
        notes="Turbo models do not support the extract/lego/complete tasks.",
    ),
    ModelSpec(
        id="acestep-v15-sft",
        display_name="ACE-Step 1.5 2B SFT",
        family="acestep",
        engine="acestep",
        description=(
            "2B supervised fine-tune. Very high quality per gigabyte, 50 steps with "
            "guidance, fits a 6 GB GPU and is the recommended CPU-capable ACE-Step build."
        ),
        repo_id="ACE-Music/acestep-v15-sft",
        approx_size_gb=13.9,
        license="MIT",
        license_url="https://github.com/ace-step/ACE-Step-1.5/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "continuation",
            "repaint",
            "cover",
            "variation",
            "multilingual",
            "genre_control",
            "bpm",
            "key",
            "duration_control",
            "quantization",
        ),
        min_ram_gb=16,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        supports_quantization=True,
        required_package="acestep",
        runtime_modules=("acestep", "torch", "transformers"),
        components=(
            Component(ACE_CORE, ".", 9.4, "Core bundle (VAE, text encoder, LM)", provides=("vae", "Qwen3-Embedding-0.6B")),
            Component("ACE-Music/acestep-v15-sft", "acestep-v15-sft", 4.5, "2B SFT DiT"),
        ),
        quality_rank=92,
        license_note="Code and weights MIT.",
        notes="CPU works but expect roughly 10-30x realtime per minute of audio.",
    ),
    ModelSpec(
        id="acestep-v15-turbo",
        display_name="ACE-Step 1.5 2B Turbo",
        family="acestep",
        engine="acestep",
        description=(
            "2B DiT distilled to 8 steps. Fast, memory-light and still musical; the "
            "sensible default on 4-8 GB GPUs."
        ),
        repo_id="ACE-Music/acestep-v15-turbo-shift3",
        approx_size_gb=13.9,
        license="MIT",
        license_url="https://github.com/ace-step/ACE-Step-1.5/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "continuation",
            "repaint",
            "cover",
            "variation",
            "multilingual",
            "genre_control",
            "bpm",
            "key",
            "duration_control",
            "quantization",
        ),
        min_ram_gb=12,
        min_vram_gb=4,
        recommended_vram_gb=6,
        cpu_supported=True,
        supports_quantization=True,
        required_package="acestep",
        runtime_modules=("acestep", "torch", "transformers"),
        components=(
            Component(ACE_CORE, ".", 9.4, "Core bundle (VAE, text encoder, LM)", provides=("vae", "Qwen3-Embedding-0.6B")),
            Component("ACE-Music/acestep-v15-turbo-shift3", "acestep-v15-turbo", 4.5, "2B Turbo DiT (shift-3)"),
        ),
        quality_rank=88,
        license_note="Code and weights MIT.",
        notes="Turbo models do not support the extract/lego/complete tasks.",
    ),
    ModelSpec(
        id="acestep-v15-base",
        display_name="ACE-Step 1.5 2B Base",
        family="acestep",
        engine="acestep",
        description=(
            "2B base DiT with the full task set (extract, lego, complete) for stem work "
            "and custom editing workflows."
        ),
        repo_id="ACE-Music/acestep-v15-base",
        approx_size_gb=13.9,
        license="MIT",
        license_url="https://github.com/ace-step/ACE-Step-1.5/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "continuation",
            "repaint",
            "cover",
            "variation",
            "multilingual",
            "genre_control",
            "bpm",
            "key",
            "duration_control",
            "quantization",
            "stems",
        ),
        min_ram_gb=16,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        supports_quantization=True,
        required_package="acestep",
        runtime_modules=("acestep", "torch", "transformers"),
        components=(
            Component(ACE_CORE, ".", 9.4, "Core bundle (VAE, text encoder, LM)", provides=("vae", "Qwen3-Embedding-0.6B")),
            Component("ACE-Music/acestep-v15-base", "acestep-v15-base", 4.5, "2B Base DiT"),
        ),
        quality_rank=90,
        license_note="Code and weights MIT.",
        tasks=("text2music", "extract", "lego", "complete", "repaint", "cover"),
    ),
)

# GGUF suite published for the acestep.cpp GGML runtime. The repository holds
# every quantisation of every component (~97 GB); each entry below names only
# the four files a run needs, so the download stays 5-8 GB.
GGUF_REPO = "Serveurperso/ACE-Step-1.5-GGUF"
GGUF_LICENSE_URL = "https://github.com/ServeurpersoCom/acestep.cpp/blob/master/LICENSE"
GGUF_CAPABILITIES: tuple[Capability, ...] = (
    "text2music",
    "lyrics",
    "vocals",
    "instrumental",
    "cover",
    "repaint",
    "variation",
    "multilingual",
    "genre_control",
    "bpm",
    "key",
    "duration_control",
    "batch",
)


def _gguf_components(lm_file: str, lm_size: float, lm_label: str) -> tuple[Component, ...]:
    return (
        Component(
            GGUF_REPO,
            ".",
            0.75,
            "Qwen3 text encoder (Q8_0)",
            provides=("Qwen3-Embedding-0.6B-Q8_0.gguf",),
            patterns=("Qwen3-Embedding-0.6B-Q8_0.gguf",),
        ),
        Component(
            GGUF_REPO,
            ".",
            lm_size,
            lm_label,
            provides=(lm_file,),
            patterns=(lm_file,),
        ),
        Component(
            GGUF_REPO,
            ".",
            2.4,
            "Turbo DiT (Q8_0)",
            provides=("acestep-v15-turbo-Q8_0.gguf",),
            patterns=("acestep-v15-turbo-Q8_0.gguf",),
        ),
        Component(
            GGUF_REPO,
            ".",
            0.32,
            "VAE (BF16)",
            provides=("vae-BF16.gguf",),
            patterns=("vae-BF16.gguf",),
        ),
    )


ACE_GGUF_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="acestep-gguf-turbo-q8",
        display_name="ACE-Step 1.5 Turbo GGUF (Q8_0, 1.7B LM)",
        family="acestep_gguf",
        engine="acestep_gguf",
        description=(
            "The ACE-Step 1.5 turbo song model as GGUF quantised weights: Qwen3 text "
            "encoder Q8_0, 1.7B planner Q8_0, turbo DiT Q8_0 and a BF16 VAE. Runs on CPU, "
            "CUDA, Metal or Vulkan through the acestep.cpp GGML runtime instead of PyTorch."
        ),
        repo_id=GGUF_REPO,
        approx_size_gb=5.4,
        license="MIT",
        license_url=GGUF_LICENSE_URL,
        capabilities=GGUF_CAPABILITIES,
        min_ram_gb=8,
        min_vram_gb=0,
        recommended_vram_gb=4,
        cpu_supported=True,
        required_package="acestep.cpp (ace-lm + ace-synth)",
        runtime_modules=(),
        runtime_binaries=("ace-lm", "ace-synth"),
        components=_gguf_components(
            "acestep-5Hz-lm-1.7B-Q8_0.gguf", 1.9, "5Hz planner 1.7B (Q8_0)"
        ),
        quality_rank=87,
        license_note=(
            "Weights MIT (ACE-Step); acestep.cpp is MIT. Quantisation by the community "
            "converter - check the GGUF card before redistributing."
        ),
        notes=(
            "Needs a local acestep.cpp build: clone it, run buildcpu.cmd / buildcuda.cmd, "
            "then set LOCALSONG_ACESTEP_CPP to the checkout folder."
        ),
    ),
    ModelSpec(
        id="acestep-gguf-turbo-q8-4b",
        display_name="ACE-Step 1.5 Turbo GGUF (Q8_0, 4B LM)",
        family="acestep_gguf",
        engine="acestep_gguf",
        description=(
            "As the 1.7B GGUF set but with the 4B planner, which writes stronger lyrics "
            "and audio codes. Same DiT and VAE, about 2.3 GB more on disk and in RAM."
        ),
        repo_id=GGUF_REPO,
        approx_size_gb=7.7,
        license="MIT",
        license_url=GGUF_LICENSE_URL,
        capabilities=GGUF_CAPABILITIES,
        min_ram_gb=12,
        min_vram_gb=0,
        recommended_vram_gb=8,
        cpu_supported=True,
        required_package="acestep.cpp (ace-lm + ace-synth)",
        runtime_modules=(),
        runtime_binaries=("ace-lm", "ace-synth"),
        components=_gguf_components(
            "acestep-5Hz-lm-4B-Q8_0.gguf", 4.2, "5Hz planner 4B (Q8_0)"
        ),
        quality_rank=90,
        license_note=(
            "Weights MIT (ACE-Step); acestep.cpp is MIT. Quantisation by the community "
            "converter - check the GGUF card before redistributing."
        ),
        notes=(
            "The 4B planner skips Q4_K_M upstream because it degrades audio codes; Q8_0 "
            "is the smallest safe quantisation."
        ),
    ),
)

HEART_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="heartmula-oss-3b",
        display_name="HeartMuLa OSS 3B",
        family="heartmula",
        engine="heartmula",
        description=(
            "Lyrics-conditioned full-song generation with multilingual vocals, genre tags "
            "and musical structure. Pairs with HeartCodec."
        ),
        repo_id="HeartMuLa/HeartMuLa-oss-3B",
        approx_size_gb=21.0,
        license="Apache-2.0",
        license_url="https://github.com/HeartMuLa/heartlib/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "multilingual",
            "genre_control",
            "structure",
            "duration_control",
        ),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=12,
        cpu_supported=False,
        required_package="heartlib",
        runtime_modules=("heartlib", "torch", "transformers"),
        components=(
            Component("HeartMuLa/HeartMuLaGen", ".", 0.1, "Generation config + tokenizer", provides=("gen_config.json", "tokenizer.json")),
            Component("HeartMuLa/HeartMuLa-oss-3B", "HeartMuLa-oss-3B", 14.7, "MuLa 3B checkpoint"),
            Component("HeartMuLa/HeartCodec-oss-20260123", "HeartCodec-oss", 6.2, "HeartCodec"),
        ),
        quality_rank=94,
        license_note="Repository Apache-2.0; confirm the checkpoint card before commercial use.",
        notes="Requires the official heartlib package. CPU inference is not supported.",
    ),
    ModelSpec(
        id="heartmula-oss-3b-rl",
        display_name="HeartMuLa RL OSS 3B",
        family="heartmula",
        engine="heartmula",
        description=(
            "Reinforcement-learning-tuned HeartMuLa 3B: stronger prompt adherence and vocal "
            "delivery than the base OSS checkpoint."
        ),
        repo_id="HeartMuLa/HeartMuLa-RL-oss-3B-20260123",
        approx_size_gb=21.0,
        license="Apache-2.0",
        license_url="https://github.com/HeartMuLa/heartlib/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "multilingual",
            "genre_control",
            "structure",
            "duration_control",
        ),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=12,
        cpu_supported=False,
        required_package="heartlib",
        runtime_modules=("heartlib", "torch", "transformers"),
        components=(
            Component("HeartMuLa/HeartMuLaGen", ".", 0.1, "Generation config + tokenizer", provides=("gen_config.json", "tokenizer.json")),
            Component(
                "HeartMuLa/HeartMuLa-RL-oss-3B-20260123",
                "HeartMuLa-oss-3B",
                14.7,
                "RL-tuned MuLa 3B checkpoint",
            ),
            Component("HeartMuLa/HeartCodec-oss-20260123", "HeartCodec-oss", 6.2, "HeartCodec"),
        ),
        quality_rank=97,
        license_note="Repository Apache-2.0; confirm the checkpoint card before commercial use.",
        notes="Uses the same HeartCodec as the base checkpoint.",
    ),
)

YUE_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="yue2-3b",
        display_name="YuE2 3B",
        family="yue",
        engine="yue2",
        description=(
            "Frontier lyrics-to-song model with symbolic planning, 48 kHz stereo output and "
            "zero-shot covers. Non-commercial licence on the weights."
        ),
        repo_id="m-a-p/YuE2-3B",
        approx_size_gb=7.3,
        license="CC BY-NC 4.0 (weights)",
        license_url="https://github.com/multimodal-art-projection/YuE/blob/main/MODEL_LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "cover",
            "multilingual",
            "genre_control",
            "structure",
            "duration_control",
        ),
        min_ram_gb=32,
        min_vram_gb=24,
        recommended_vram_gb=24,
        cpu_supported=False,
        required_package="yue2",
        runtime_modules=("yue2", "torch", "transformers"),
        components=(
            Component("m-a-p/YuE2-3B", "YuE2-3B", 6.8, "YuE2 3B song model", cache=True),
            Component("m-a-p/YuE2-Vae", "YuE2-Vae", 0.5, "YuE2 VAE decoder", cache=True),
        ),
        quality_rank=98,
        license_note=(
            "Model weights are CC BY-NC 4.0 with additional creator permission: personal and "
            "creator use (including monetising your own songs) is allowed; companies need a "
            "commercial licence. Not commercially unrestricted."
        ),
        notes="Requires an NVIDIA GPU with BF16 and 24 GB VRAM.",
    ),
)

MUSICGEN_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="musicgen-small",
        display_name="MusicGen Small (300M)",
        family="musicgen",
        engine="musicgen",
        description=(
            "Fast instrumental text-to-music. Useful for sketching ideas and background beds; "
            "no vocals."
        ),
        repo_id="facebook/musicgen-small",
        approx_size_gb=5.4,
        license="CC BY-NC 4.0 (weights)",
        license_url="https://huggingface.co/facebook/musicgen-small",
        capabilities=(
            "text2music",
            "instrumental",
            "genre_control",
            "duration_control",
            "batch",
            "variation",
        ),
        min_ram_gb=8,
        min_vram_gb=2,
        recommended_vram_gb=4,
        cpu_supported=True,
        required_package="transformers",
        runtime_modules=("transformers", "torch"),
        components=(Component("facebook/musicgen-small", "musicgen-small", 5.4, "MusicGen Small"),),
        quality_rank=62,
        license_note="Code MIT, weights CC BY-NC 4.0: non-commercial only.",
        notes="Instrumental only by design.",
    ),
    ModelSpec(
        id="musicgen-medium",
        display_name="MusicGen Medium (1.5B)",
        family="musicgen",
        engine="musicgen",
        description=(
            "Higher-fidelity instrumental generation with better long-form structure than Small."
        ),
        repo_id="facebook/musicgen-medium",
        approx_size_gb=11.1,
        license="CC BY-NC 4.0 (weights)",
        license_url="https://huggingface.co/facebook/musicgen-medium",
        capabilities=(
            "text2music",
            "instrumental",
            "genre_control",
            "duration_control",
            "batch",
            "variation",
        ),
        min_ram_gb=12,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        required_package="transformers",
        runtime_modules=("transformers", "torch"),
        components=(
            Component("facebook/musicgen-medium", "musicgen-medium", 11.1, "MusicGen Medium"),
        ),
        quality_rank=74,
        license_note="Code MIT, weights CC BY-NC 4.0: non-commercial only.",
        notes="Instrumental only by design.",
    ),
    ModelSpec(
        id="musicgen-large",
        display_name="MusicGen Large (3.3B)",
        family="musicgen",
        engine="musicgen",
        description="The strongest MusicGen checkpoint for instrumental texture and harmony.",
        repo_id="facebook/musicgen-large",
        approx_size_gb=19.1,
        license="CC BY-NC 4.0 (weights)",
        license_url="https://huggingface.co/facebook/musicgen-large",
        capabilities=(
            "text2music",
            "instrumental",
            "genre_control",
            "duration_control",
            "batch",
            "variation",
        ),
        min_ram_gb=24,
        min_vram_gb=10,
        recommended_vram_gb=16,
        cpu_supported=False,
        required_package="transformers",
        runtime_modules=("transformers", "torch"),
        components=(Component("facebook/musicgen-large", "musicgen-large", 19.1, "MusicGen Large"),),
        quality_rank=80,
        license_note="Code MIT, weights CC BY-NC 4.0: non-commercial only.",
        notes="Instrumental only by design.",
    ),
    ModelSpec(
        id="musicgen-melody",
        display_name="MusicGen Melody (1.5B)",
        family="musicgen",
        engine="musicgen",
        description=(
            "Melody-conditioned instrumental generation: hum or upload a melody and MusicGen "
            "arranges around it."
        ),
        repo_id="facebook/musicgen-melody",
        approx_size_gb=8.6,
        license="CC BY-NC 4.0 (weights)",
        license_url="https://huggingface.co/facebook/musicgen-melody",
        capabilities=(
            "text2music",
            "instrumental",
            "melody",
            "continuation",
            "genre_control",
            "duration_control",
        ),
        min_ram_gb=12,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        required_package="transformers",
        runtime_modules=("transformers", "torch"),
        components=(
            Component("facebook/musicgen-melody", "musicgen-melody", 8.6, "MusicGen Melody"),
        ),
        quality_rank=76,
        license_note="Code MIT, weights CC BY-NC 4.0: non-commercial only.",
        notes="Instrumental only: melody conditioning, not singing.",
    ),
)

SPECS: tuple[ModelSpec, ...] = (
    *ACE_SPECS,
    *ACE_GGUF_SPECS,
    *HEART_SPECS,
    *YUE_SPECS,
    *MUSICGEN_SPECS,
)

MODEL_INDEX: dict[str, ModelSpec] = {spec.id: spec for spec in SPECS}

DEFAULT_MODEL_ID = "acestep-v15-turbo"
QUALITY_RECOMMENDATION_ORDER = ("acestep", "acestep_gguf", "heartmula", "yue", "musicgen")


def get_spec(model_id: str) -> ModelSpec:
    spec = MODEL_INDEX.get(model_id)
    if spec is None:
        raise KeyError(f"Unknown model id: {model_id}")
    return spec


def by_family(family: str) -> list[ModelSpec]:
    return [spec for spec in SPECS if spec.family == family]


def recommended_for_hardware(vram_gb: float, ram_gb: float, cpu_only: bool) -> ModelSpec:
    """Pick the highest quality_rank spec the machine can actually load."""
    best: ModelSpec | None = None
    for spec in SPECS:
        if cpu_only and not spec.cpu_supported:
            continue
        if not cpu_only and vram_gb < spec.min_vram_gb:
            continue
        if ram_gb < spec.min_ram_gb:
            continue
        if best is None or spec.quality_rank > best.quality_rank:
            best = spec
    return best or MODEL_INDEX["musicgen-small"]
