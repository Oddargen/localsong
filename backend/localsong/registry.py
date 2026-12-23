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
    # Adapter checkpoints: folder of the base checkpoint to initialise and the
    # subfolder holding adapter_model.safetensors / adapter_config.json.
    base_checkpoint: str = ""
    lora_folder: str = ""

    @property
    def family_label(self) -> str:
        return FAMILY_LABELS.get(self.family, self.family)

    @property
    def runtime_env(self) -> str:
        """Environment variable that overrides where the native runtime is."""
        if not self.runtime_binaries:
            return ""
        from .engines.native import runtime_env

        return runtime_env(self.engine)

    @property
    def runtime_label(self) -> str:
        """Human name of the native runtime, e.g. `audio.cpp`."""
        if not self.runtime_binaries:
            return ""
        from .engines.native import runtime_label

        return runtime_label(self.engine)

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities


FAMILY_LABELS = {
    "acestep": "ACE-Step 1.5",
    "acestep_gguf": "ACE-Step 1.5 GGUF",
    "acestep_v1": "ACE-Step v1",
    "heartmula": "HeartMuLa",
    "minimax": "MiniMax Music 3",
    "ace_music": "ACE Music V1 Flash",
    "moss_soundeffect": "MOSS-SoundEffect v2",
    "stable_audio": "Stable Audio 3",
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
    "acestep_v1": (
        "The original 3.5B ACE-Step model, Apache-2.0 and lighter than 1.5. Uses the "
        "ACE-Step 1.0 pipeline; the adapter is not written yet."
    ),
    "minimax": (
        "MiniMax Music 3: lyrics-conditioned full songs up to five minutes. The GGUF "
        "package runs on the audio.cpp GGML runtime; the original diffusers checkpoint "
        "is catalogued but has no adapter here."
    ),
    "ace_music": (
        "ACE Music V1 Flash: up to ten minutes of 48 kHz stereo songs with vocals in 30 "
        "languages, or instrumentals. The self-contained GGUF packages run on the "
        "audio.cpp GGML runtime."
    ),
    "moss_soundeffect": (
        "MOSS-SoundEffect v2: text-to-sound-effect model for ambience, urban scenes, "
        "creatures and human actions from English or Chinese descriptions, up to 30 "
        "seconds at 48 kHz mono. The GGUF packages run on the audio.cpp GGML runtime."
    ),
    "stable_audio": (
        "Stable Audio 3 Small from Stability AI: a 0.5B music DiT with a T5Gemma "
        "text encoder. The GGUF set runs on the sa3.cpp GGML runtime."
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

# Families below are catalogued from their upstream cards but have no inference
# adapter in this build. `engine=""` means: download, verify and delete work;
# the Models page says "adapter not implemented" and generation is refused.
CATALOGUE_ONLY_NOTE = (
    "Catalogue entry only: weights can be downloaded, verified and deleted, but "
    "this build has no inference adapter for it yet, so generation is refused."
)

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
    ModelSpec(
        id="acestep-v15-vocals-lora",
        display_name="ACE-Step 1.5 Vocals LoRA (a cappella)",
        family="acestep",
        engine="acestep",
        description=(
            "Vocals-only generator: the 2B Base checkpoint with the TTS-AGI vocals LoRA, "
            "which makes ACE-Step sing unaccompanied when the prompt describes only a "
            "voice. Works with the model's multilingual lyrics, including Bengali (bn)."
        ),
        repo_id="TTS-AGI/acestep-vocals-lora",
        approx_size_gb=14.25,
        license="Apache-2.0",
        license_url="https://huggingface.co/TTS-AGI/acestep-vocals-lora",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "multilingual",
            "genre_control",
            "duration_control",
        ),
        min_ram_gb=16,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        supports_quantization=False,
        required_package="acestep",
        runtime_modules=("acestep", "torch", "transformers", "peft"),
        components=(
            Component(
                ACE_CORE,
                ".",
                9.4,
                "Core bundle (VAE, text encoder, LM)",
                provides=("vae", "Qwen3-Embedding-0.6B"),
            ),
            Component("ACE-Music/acestep-v15-base", "acestep-v15-base", 4.5, "2B Base DiT"),
            Component(
                "TTS-AGI/acestep-vocals-lora",
                "vocals-lora",
                0.35,
                "Vocals-only LoRA adapter",
                provides=("adapter_model.safetensors", "adapter_config.json"),
                patterns=("adapter_model.safetensors", "adapter_config.json"),
            ),
        ),
        quality_rank=89,
        license_note=(
            "LoRA and base weights Apache-2.0. The adapter was trained on synthetic "
            "LeVo 2 vocals, not recordings of a real singer."
        ),
        notes=(
            "Generates unaccompanied sung vocals (a cappella). Select Bengali (bn) or "
            "another ACE-Step language for the lyrics; the LoRA removes most "
            "accompaniment without touching diction. Defaults to 50 steps and guidance "
            "7.0 on the CFG Base checkpoint, with dcw disabled."
        ),
        base_checkpoint="acestep-v15-base",
        lora_folder="vocals-lora",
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

# --- Catalogued 2026 releases ------------------------------------------------
# Metadata below was read from each repository's own API entry and card
# (file list, summed size, licence field, gating) - nothing is estimated except
# hardware figures, which are marked as such in the notes.
MINIMAX_CARD = "https://huggingface.co/MiniMaxAI/MiniMax-Music3"
MINIMAX_GGUF = "audio-cpp/MiniMax-Music3-GGUF"
ACE_MUSIC_CARD = "https://huggingface.co/ACE-Music/ACE-Music-V1-Flash"
ACE_MUSIC_GGUF = "audio-cpp/ACE-Music-V1-Flash-GGUF"
MOSS_SFX_CARD = "https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0"
MOSS_SFX_GGUF = "audio-cpp/audio.cpp-gguf"
MOSS_SFX_PREFIX = "MOSS-SoundEffect-v2-GGUF"
ACE_MUSIC_CAPABILITIES: tuple[Capability, ...] = (
    "text2music",
    "lyrics",
    "vocals",
    "instrumental",
    "multilingual",
    "genre_control",
    "duration_control",
)
ACE_V1_REPO = "ACE-Music/ACE-Step-v1-3.5B"
SA3_REPO = "stabilityai/stable-audio-3-small-music"
SA3_GGUF = "thepatch/stable-audio-3-small-music-GGUF"
SA3_T5_GGUF = "thepatch/t5gemma-b-b-ul2-GGUF"

ACE_MUSIC_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="ace-music-v1-flash-gguf-q8",
        display_name="ACE Music V1 Flash GGUF (Q8_0)",
        family="ace_music",
        engine="ace_music_gguf",
        description=(
            "ACE Music V1 Flash as a self-contained GGUF: looped language model, text "
            "encoders, DiT and stereo waveform decoder in one file. Full songs up to ten "
            "minutes in 30 languages, or instrumentals, at 48 kHz stereo."
        ),
        repo_id=ACE_MUSIC_GGUF,
        approx_size_gb=6.77,
        license="ACE Music v1 Flash Community Licence",
        license_url=ACE_MUSIC_CARD + "/blob/main/LICENSE",
        capabilities=ACE_MUSIC_CAPABILITIES,
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=10,
        cpu_supported=True,
        required_package="audio.cpp (audiocpp_cli)",
        runtime_modules=(),
        runtime_binaries=("audiocpp_cli",),
        components=(
            Component(
                ACE_MUSIC_GGUF,
                ".",
                6.77,
                "ACE Music V1 Flash (Q8_0, self-contained)",
                provides=("ace-music-v1-flash-q8_0.gguf",),
                patterns=("ace-music-v1-flash-q8_0.gguf",),
            ),
        ),
        quality_rank=96,
        license_note=(
            "Weights use the ACE Music v1 Flash Community Licence, not Apache-2.0: "
            "visible ACE Music attribution is required and commercial or "
            "music-generation-service terms apply. The runtime code is Apache-2.0."
        ),
        notes=(
            "Runs on the audio.cpp GGML runtime (audiocpp_cli --family ace_music). "
            "Install audio.cpp from Settings → Backend packages, then generate here. "
            "Covers the model's 30 sung languages; Bengali is not one of them. Q8_0 is "
            "the recommended package for lyric coverage."
        ),
    ),
    ModelSpec(
        id="ace-music-v1-flash-gguf-q4",
        display_name="ACE Music V1 Flash GGUF (Q4_0)",
        family="ace_music",
        engine="ace_music_gguf",
        description=(
            "Smaller Q4_0 package of ACE Music V1 Flash: the same self-contained song "
            "model in 4.89 GB, with lower memory use than Q8_0 and slightly weaker "
            "lyric recall."
        ),
        repo_id=ACE_MUSIC_GGUF,
        approx_size_gb=4.89,
        license="ACE Music v1 Flash Community Licence",
        license_url=ACE_MUSIC_CARD + "/blob/main/LICENSE",
        capabilities=ACE_MUSIC_CAPABILITIES,
        min_ram_gb=12,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        required_package="audio.cpp (audiocpp_cli)",
        runtime_modules=(),
        runtime_binaries=("audiocpp_cli",),
        components=(
            Component(
                ACE_MUSIC_GGUF,
                ".",
                4.89,
                "ACE Music V1 Flash (Q4_0, self-contained)",
                provides=("ace-music-v1-flash-q4_0.gguf",),
                patterns=("ace-music-v1-flash-q4_0.gguf",),
            ),
        ),
        quality_rank=92,
        license_note=(
            "Weights use the ACE Music v1 Flash Community Licence, not Apache-2.0: "
            "visible ACE Music attribution is required and commercial or "
            "music-generation-service terms apply. The runtime code is Apache-2.0."
        ),
        notes=(
            "Runs on the audio.cpp GGML runtime (audiocpp_cli --family ace_music). "
            "Use this package on 8 GB GPUs; Q8_0 is the better choice when memory allows. "
            "Covers the model's 30 sung languages; Bengali is not one of them."
        ),
    ),
)

MOSS_SFX_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="moss-soundeffect-v2-gguf-q8",
        display_name="MOSS-SoundEffect v2 GGUF (Q8_0)",
        description=(
            "Text-to-sound-effect model: generates ambience, urban scenes, creatures and "
            "human actions from English or Chinese descriptions, up to 30 seconds at "
            "48 kHz mono. Q8_0 package for audio.cpp."
        ),
        family="moss_soundeffect",
        engine="moss_soundeffect_gguf",
        repo_id=MOSS_SFX_GGUF,
        approx_size_gb=4.0,
        license="Apache-2.0",
        license_url=MOSS_SFX_CARD,
        capabilities=("text2music", "instrumental", "duration_control"),
        min_ram_gb=12,
        min_vram_gb=10,
        recommended_vram_gb=12,
        cpu_supported=True,
        supports_quantization=False,
        required_package="audio.cpp (audiocpp_cli)",
        runtime_modules=(),
        runtime_binaries=("audiocpp_cli",),
        components=(
            Component(
                MOSS_SFX_GGUF,
                ".",
                4.0,
                "MOSS-SoundEffect v2 (Q8_0, self-contained)",
                provides=(f"{MOSS_SFX_PREFIX}/moss-soundeffect-v2-q8_0.gguf",),
                patterns=(f"{MOSS_SFX_PREFIX}/moss-soundeffect-v2-q8_0.gguf",),
            ),
        ),
        quality_rank=84,
        license_note="Upstream model and the audio.cpp GGUF conversion are Apache-2.0.",
        notes=(
            "Generates sound effects, not songs or vocals. Runs on the audio.cpp GGML "
            "runtime (audiocpp_cli --family moss_soundeffect). Prompts are English or "
            "Chinese; duration is capped at 30 seconds."
        ),
    ),
    ModelSpec(
        id="moss-soundeffect-v2-gguf-bf16",
        display_name="MOSS-SoundEffect v2 GGUF (BF16)",
        description=(
            "Full-precision BF16 package of MOSS-SoundEffect v2: same text-to-sound "
            "effect model up to 30 seconds at 48 kHz mono, with higher memory use than "
            "Q8_0."
        ),
        family="moss_soundeffect",
        engine="moss_soundeffect_gguf",
        repo_id=MOSS_SFX_GGUF,
        approx_size_gb=6.63,
        license="Apache-2.0",
        license_url=MOSS_SFX_CARD,
        capabilities=("text2music", "instrumental", "duration_control"),
        min_ram_gb=16,
        min_vram_gb=12,
        recommended_vram_gb=16,
        cpu_supported=True,
        supports_quantization=False,
        required_package="audio.cpp (audiocpp_cli)",
        runtime_modules=(),
        runtime_binaries=("audiocpp_cli",),
        components=(
            Component(
                MOSS_SFX_GGUF,
                ".",
                6.63,
                "MOSS-SoundEffect v2 (BF16, self-contained)",
                provides=(f"{MOSS_SFX_PREFIX}/moss-soundeffect-v2-bf16.gguf",),
                patterns=(f"{MOSS_SFX_PREFIX}/moss-soundeffect-v2-bf16.gguf",),
            ),
        ),
        quality_rank=86,
        license_note="Upstream model and the audio.cpp GGUF conversion are Apache-2.0.",
        notes=(
            "Generates sound effects, not songs or vocals. BF16 uses about 11.3 GB of "
            "VRAM on CUDA; prefer Q8_0 if memory is tighter. Duration is capped at 30 "
            "seconds."
        ),
    ),
)

CATALOGUE_SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="minimax-music3",
        display_name="MiniMax Music 3",
        family="minimax",
        engine="",
        description=(
            "Lyrics-conditioned full songs up to five minutes with expressive vocals and "
            "long-range structure, from MiniMax. Diffusers checkpoint set (transformer, "
            "language model, flow-matching VAE, vocoder)."
        ),
        repo_id="MiniMaxAI/MiniMax-Music3",
        approx_size_gb=53.4,
        license="MiniMax Music 3 Community Licence",
        license_url=MINIMAX_CARD,
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "duration_control",
        ),
        min_ram_gb=32,
        min_vram_gb=24,
        recommended_vram_gb=32,
        cpu_supported=False,
        required_package="minimax-music3",
        runtime_modules=(),
        components=(
            Component(
                "MiniMaxAI/MiniMax-Music3",
                ".",
                53.4,
                "Diffusers checkpoint set (transformer, LM, VAE, vocoder)",
                provides=("transformer", "language_model", "flowmatching_vae.pth"),
            ),
        ),
        quality_rank=95,
        license_note=(
            "The repository declares no OSI licence; the model card links a MiniMax "
            "community licence. Read it before any commercial use."
        ),
        notes=CATALOGUE_ONLY_NOTE + " Hardware figures are estimates from the checkpoint size.",
    ),
    ModelSpec(
        id="minimax-music3-gguf-q8",
        display_name="MiniMax Music 3 GGUF (Q8_0)",
        family="minimax",
        engine="minimax_gguf",
        description=(
            "The same MiniMax Music 3 pipeline as GGUF: language model Q8_0, transformer "
            "Q8_0, RVQ depth decoder Q8_0 plus F32 condition encoder and vocoder."
        ),
        repo_id=MINIMAX_GGUF,
        approx_size_gb=12.6,
        license="MiniMax Music 3 Community Licence",
        license_url=MINIMAX_CARD,
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "duration_control",
        ),
        min_ram_gb=16,
        min_vram_gb=8,
        recommended_vram_gb=12,
        cpu_supported=True,
        required_package="audio.cpp (audiocpp_cli)",
        runtime_modules=(),
        runtime_binaries=("audiocpp_cli",),
        components=(
            Component(
                MINIMAX_GGUF,
                ".",
                9.21,
                "Language model (Q8_0)",
                provides=("language_model_q8_0.gguf",),
                patterns=("language_model_q8_0.gguf",),
            ),
            Component(
                MINIMAX_GGUF,
                ".",
                2.43,
                "Flow transformer (Q8_0)",
                provides=("transformer_q8_0.gguf",),
                patterns=("transformer_q8_0.gguf",),
            ),
            Component(
                MINIMAX_GGUF,
                ".",
                0.67,
                "RVQ depth decoder (Q8_0)",
                provides=("rvq_depth_decoder_q8_0.gguf",),
                patterns=("rvq_depth_decoder_q8_0.gguf",),
            ),
            Component(
                MINIMAX_GGUF,
                ".",
                0.09,
                "Condition encoder",
                provides=("condition_encoder.gguf",),
                patterns=("condition_encoder.gguf",),
            ),
            Component(
                MINIMAX_GGUF,
                ".",
                0.20,
                "Vocoder",
                provides=("vocoder.gguf",),
                patterns=("vocoder.gguf",),
            ),
            Component(
                MINIMAX_GGUF,
                ".",
                0.02,
                "Component configs and tokenizer",
                provides=("config.json", "tokenizer/tokenizer.json"),
                patterns=("config.json", "config/*.json", "tokenizer/*.json"),
            ),
        ),
        quality_rank=93,
        license_note=(
            "Weights carry the MiniMax community licence; the GGUF conversion adds no terms."
        ),
        notes=(
            "Runs on the audio.cpp GGML runtime (audiocpp_cli --family minimax_music3). "
            "Install audio.cpp from Settings → Backend packages, then generate here."
        ),
    ),
    ModelSpec(
        id="acestep-v1-3-5b",
        display_name="ACE-Step v1 3.5B",
        family="acestep_v1",
        engine="",
        description=(
            "The original ACE-Step 3.5B text-to-music model (diffusers layout: ACE-Step "
            "transformer, DCAE, vocoder, UMT5 text encoder). Apache-2.0, and lighter than "
            "the 1.5 checkpoints."
        ),
        repo_id=ACE_V1_REPO,
        approx_size_gb=7.7,
        license="Apache-2.0",
        license_url="https://github.com/ace-step/ACE-Step/blob/main/LICENSE",
        capabilities=(
            "text2music",
            "lyrics",
            "vocals",
            "instrumental",
            "duration_control",
        ),
        min_ram_gb=16,
        min_vram_gb=6,
        recommended_vram_gb=8,
        cpu_supported=True,
        required_package="ace-step (v1 pipeline)",
        runtime_modules=(),
        components=(
            Component(
                ACE_V1_REPO,
                ".",
                7.7,
                "ACE-Step v1 checkpoint set",
                provides=(
                    "ace_step_transformer",
                    "music_dcae_f8c8",
                    "music_vocoder",
                    "umt5-base",
                ),
            ),
        ),
        quality_rank=76,
        license_note="Code and weights Apache-2.0.",
        notes=(
            CATALOGUE_ONLY_NOTE + " ACE-Step v1 uses the 1.0 pipeline, which is a "
            "different API from the 1.5 adapters, and no GGUF conversion is published "
            "for it — audio.cpp's ace_step family is ACE-Step 1.5 only."
        ),
    ),
    ModelSpec(
        id="stable-audio-3-small-music",
        display_name="Stable Audio 3 Small (music)",
        family="stable_audio",
        engine="",
        description=(
            "Stability AI's small music model from the Stable Audio 3 family: a 0.5B DiT "
            "with a T5Gemma text encoder, about 3.3 GB. Gated repository."
        ),
        repo_id=SA3_REPO,
        approx_size_gb=3.3,
        license="Stability AI Community Licence",
        license_url="https://huggingface.co/stabilityai/stable-audio-3-small-music",
        capabilities=("text2music", "instrumental", "duration_control"),
        min_ram_gb=8,
        min_vram_gb=4,
        recommended_vram_gb=6,
        cpu_supported=True,
        required_package="stable-audio-3",
        runtime_modules=(),
        components=(
            Component(
                SA3_REPO,
                ".",
                3.3,
                "DiT + T5Gemma text encoder",
                provides=("model.safetensors", "t5gemma-b-b-ul2"),
            ),
        ),
        quality_rank=70,
        license_note=(
            "Stability AI Community Licence: read the gated card before use. The "
            "repository requires accepting its terms and an HF_TOKEN to download."
        ),
        notes=CATALOGUE_ONLY_NOTE,
        hf_gated=True,
    ),
    ModelSpec(
        id="stable-audio-3-small-music-gguf-q8",
        display_name="Stable Audio 3 Small GGUF (Q8_0)",
        family="stable_audio",
        engine="stable_audio_gguf",
        description=(
            "Q8_0 GGUF conversion of Stable Audio 3 Small: 0.5B DiT plus the SAME-S "
            "conditioning encoder, under 1 GB together."
        ),
        repo_id=SA3_GGUF,
        approx_size_gb=1.15,
        license="Stability AI Community Licence",
        license_url="https://huggingface.co/stabilityai/stable-audio-3-small-music",
        capabilities=("text2music", "instrumental", "duration_control"),
        min_ram_gb=4,
        min_vram_gb=2,
        recommended_vram_gb=4,
        cpu_supported=True,
        required_package="sa3.cpp (sa3-generate)",
        runtime_modules=(),
        runtime_binaries=("sa3-generate",),
        components=(
            Component(
                SA3_GGUF,
                ".",
                0.47,
                "0.5B DiT (Q8_0)",
                provides=("stable-audio-3-small-music-dit-0.5B-v1.0-Q8_0.gguf",),
                patterns=("stable-audio-3-small-music-dit-0.5B-v1.0-Q8_0.gguf",),
            ),
            Component(
                SA3_GGUF,
                ".",
                0.11,
                "SAME-S autoencoder (Q8_0)",
                provides=("stable-audio-3-small-music-same-s-v1.0-Q8_0.gguf",),
                patterns=("stable-audio-3-small-music-same-s-v1.0-Q8_0.gguf",),
            ),
            Component(
                SA3_GGUF,
                ".",
                0.001,
                "Conditioner sidecar (F32)",
                provides=("stable-audio-3-small-music-conditioner-v1.0-F32.gguf",),
                patterns=("stable-audio-3-small-music-conditioner-v1.0-F32.gguf",),
            ),
            Component(
                SA3_T5_GGUF,
                ".",
                0.53,
                "T5Gemma text encoder (F16)",
                provides=("t5gemma-b-b-ul2-encoder-0.3B-v1.0-F16.gguf",),
                patterns=("t5gemma-b-b-ul2-encoder-0.3B-v1.0-F16.gguf",),
            ),
            Component(
                SA3_T5_GGUF,
                ".",
                0.02,
                "Tokenizer vocabulary",
                provides=("t5gemma-b-b-ul2-v1.0-vocab.gguf",),
                patterns=("t5gemma-b-b-ul2-v1.0-vocab.gguf",),
            ),
        ),
        quality_rank=72,
        license_note=(
            "Community-licence Stable Audio 3 weights; the T5Gemma encoder ships under "
            "the Gemma licence. Read both cards before commercial use."
        ),
        notes=(
            "Runs on the sa3.cpp GGML runtime (sa3-generate). A model is five files: "
            "DiT, SAME autoencoder, conditioner, T5Gemma encoder and tokenizer. Install "
            "sa3.cpp from Settings → Backend packages, then generate here."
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
    *ACE_MUSIC_SPECS,
    *MOSS_SFX_SPECS,
    *CATALOGUE_SPECS,
    *HEART_SPECS,
    *YUE_SPECS,
    *MUSICGEN_SPECS,
)

# Families whose inference adapter is not written yet. Their models can be
# downloaded; they are never offered as runnable.
CATALOGUE_ONLY_ENGINES: frozenset[str] = frozenset({"", "acestep_v1"})


def adapter_available(spec: ModelSpec) -> bool:
    return bool(spec.engine) and spec.engine not in CATALOGUE_ONLY_ENGINES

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
        if not adapter_available(spec):
            continue
        if cpu_only and not spec.cpu_supported:
            continue
        if not cpu_only and vram_gb < spec.min_vram_gb:
            continue
        if ram_gb < spec.min_ram_gb:
            continue
        if best is None or spec.quality_rank > best.quality_rank:
            best = spec
    return best or MODEL_INDEX["musicgen-small"]
