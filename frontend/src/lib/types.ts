export type GenerationMode =
  | 'simple'
  | 'custom'
  | 'instrumental'
  | 'continue'
  | 'variation'
  | 'cover'

export type QualityProfile = 'high' | 'balanced' | 'low_memory'

export type JobStatus =
  | 'queued'
  | 'checking_hardware'
  | 'loading_model'
  | 'processing'
  | 'generating'
  | 'decoding_audio'
  | 'saving'
  | 'completed'
  | 'failed'
  | 'cancelled'

export interface Track {
  id: string
  title: string
  prompt: string
  lyrics: string
  model_id: string
  engine: string
  mode: string
  genres: string[]
  moods: string[]
  instruments: string
  bpm: number | null
  key_scale: string
  language: string
  vocal_style: string
  vocal_gender: string
  instrumental: boolean
  duration: number
  sample_rate: number
  audio_format: string
  file_size: number
  seed: number | null
  profile: string
  status: string
  favorite: boolean
  play_count: number
  created_at: string
  source_track_id: string | null
  job_id: string | null
  audio_url: string
  artwork_url: string
  waveform_url: string
  params: Record<string, unknown>
}

export interface TrackPage {
  items: Track[]
  total: number
  limit: number
  offset: number
}

export interface Job {
  id: string
  mode: string
  model_id: string
  engine: string
  profile: string
  status: JobStatus
  stage: string
  progress: number
  prompt: string
  error: string
  track_id: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  cancel_requested: boolean
  log_tail: string
}

export interface ModelCheckpoint {
  id: string
  display_name: string
  family: string
  family_label: string
  description: string
  repo_id: string
  approx_size_gb: number
  license: string
  license_url: string
  license_note: string
  capabilities: string[]
  min_ram_gb: number
  min_vram_gb: number
  recommended_vram_gb: number
  cpu_supported: boolean
  supports_quantization: boolean
  required_package: string
  components: string[]
  notes: string
  quality_rank: number
  tasks: string[]
}

export type Compatibility =
  | 'ready'
  | 'gpu_required'
  | 'vram_low'
  | 'ram_low'
  | 'runtime_missing'
  | 'adapter_missing'
  | 'unknown'

export interface ModelRecord {
  spec: ModelCheckpoint
  installed: boolean
  path: string
  size_bytes: number
  installed_at: string | null
  source: string
  verified: boolean
  loaded: boolean
  loadable: boolean
  compatibility: Compatibility
  compatibility_reason: string
  runtime_installed: boolean
  runtime_hint: string
  install_backend: string
}

export interface RuntimeRecipe {
  backend: string
  label: string
  description: string
  installed: boolean
  modules: Record<string, boolean>
  needs_internet: boolean
}

export interface InstallStatus {
  backend: string
  label: string
  status: 'idle' | 'running' | 'succeeded' | 'failed'
  started_at: number | null
  finished_at: number | null
  exit_code: number | null
  message: string
  lines: string[]
}

export interface DownloadTask {
  id: string
  model_id: string
  status: string
  bytes_total: number
  bytes_done: number
  current_file: string
  error: string
  percent: number
}

export interface HardwareInfo {
  cpu_name: string
  physical_cores: number
  logical_cores: number
  ram_total_gb: number
  ram_available_gb: number
  disks: { path: string; total_gb: number; free_gb: number; used_percent: number }[]
  gpus: { name: string; vendor: string; vram_gb: number; backend: string; driver: string }[]
  torch_installed: boolean
  torch_version: string
  cuda_available: boolean
  acceleration_backends: string[]
  recommended_device: string
  platform: string
  python_version: string
  ffmpeg_available: boolean
  ffmpeg_version: string
}

export interface SystemStatus {
  version: string
  offline: boolean
  allow_downloads: boolean
  device: string
  host: string
  port: number
  data_dir: string
  models_dir: string
  pytorch_ready: boolean
  missing_backend_packages: string[]
  active_jobs: number
  queued_jobs: number
  loaded_model: string | null
  llm_ready: boolean
}

export interface GenerationPayload {
  mode: GenerationMode
  model_id: string
  profile: QualityProfile
  title: string
  prompt: string
  lyrics: string
  negative_prompt: string
  genres: string[]
  moods: string[]
  instruments: string
  bpm: number | null
  key_scale: string
  language: string
  vocal_style: string
  vocal_gender: string
  duration: number
  instrumental: boolean
  source_track_id?: string | null
  source_upload_id?: string | null
  seed?: number | null
  advanced: AdvancedSettings
}

export interface AdvancedSettings {
  steps: number | null
  guidance_scale: number | null
  temperature: number | null
  top_k: number | null
  top_p: number | null
  batch_size: number | null
  seed: number | null
  precision: 'auto' | 'fp32' | 'fp16' | 'bf16' | null
  cpu_threads: number | null
  gpu_offload: boolean | null
  quantize: boolean | null
  repaint_start: number | null
  repaint_end: number | null
  cover_strength: number | null
}

export interface Playlist {
  id: string
  name: string
  description: string
  track_count: number
  duration: number
  created_at: string
  updated_at: string
  cover_urls: string[]
}

export interface PlaylistDetail extends Playlist {
  tracks: Track[]
}

export interface LyricsDocument {
  id: string
  title: string
  body: string
  language: string
  created_at: string
  updated_at: string
}

export interface LyricsLlmStatus {
  runtime_installed: boolean
  model_path: string
  model_exists: boolean
  ready: boolean
  message: string
}

export interface AppSettings {
  values: Record<string, unknown>
  defaults: Record<string, unknown>
  read_only: string[]
  env: {
    host: string
    port: number
    offline: boolean
    allow_downloads: boolean
    ffmpeg_available: boolean
    packages: Record<string, boolean>
  }
}

export interface ServerEvent {
  event: string
  payload: Record<string, unknown>
}

export interface UploadResult {
  id: string
  filename: string
  size: number
  duration: number
  sample_rate: number
  channels: number
}
