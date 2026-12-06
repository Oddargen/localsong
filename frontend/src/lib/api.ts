import type {
  AppSettings,
  DownloadTask,
  InstallStatus,
  RuntimeRecipe,
  GenerationPayload,
  HardwareInfo,
  Job,
  LyricsDocument,
  LyricsLlmStatus,
  ModelRecord,
  Playlist,
  PlaylistDetail,
  SystemStatus,
  Track,
  TrackPage,
  UploadResult,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
    this.name = 'ApiError'
  }
}

const BASE = ''

// The backend rejects state-changing requests without this header, which stops
// a random web page in the same browser from driving the local API.
const headers = (json: boolean): HeadersInit => ({
  'X-LocalSong-Client': 'desktop',
  ...(json ? { 'Content-Type': 'application/json' } : {}),
})

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, { ...init, headers: { ...headers(false), ...(init.headers ?? {}) } })
  } catch (error) {
    throw new ApiError(
      'Cannot reach the LocalSong backend. Is it running on http://127.0.0.1:8420 ?',
      0,
    )
  }
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body?.detail === 'string') detail = body.detail
      else if (Array.isArray(body?.detail)) {
        detail = body.detail
          .map((entry: { msg?: string; loc?: unknown[] }) => entry.msg ?? 'Invalid value')
          .join('; ')
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, response.status)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: headers(true),
  body: JSON.stringify(body),
})

export const api = {
  health: () => request<{ status: string; version: string }>('/api/health'),
  status: () => request<SystemStatus>('/api/system/status'),
  hardware: () => request<HardwareInfo>('/api/system/hardware'),
  refreshHardware: () => request<HardwareInfo>('/api/system/hardware/refresh', { method: 'POST', headers: headers(false) }),
  storage: () => request<Record<string, unknown>>('/api/system/storage'),
  memory: () => request<{ memory: Record<string, number>; gpu: Record<string, number>[] }>('/api/system/memory'),
  folders: (path = '') => request<{ name: string; path: string; free_gb?: number }[]>(`/api/system/folders?path=${encodeURIComponent(path)}`),

  runtimes: () =>
    request<{ runtimes: RuntimeRecipe[]; install: InstallStatus; allow_downloads: boolean }>(
      '/api/system/runtimes',
    ),
  installRuntime: (backend: string) =>
    request<InstallStatus>('/api/system/install', json({ backend })),
  installStatus: () => request<InstallStatus>('/api/system/install'),

  models: () => request<ModelRecord[]>('/api/models'),
  downloadModel: (modelId: string) =>
    request<DownloadTask>('/api/models/download', json({ model_id: modelId, accept_size_gb: 999 })),
  downloads: () => request<DownloadTask[]>('/api/models/downloads'),
  pauseDownload: (id: string) => request<DownloadTask>(`/api/models/downloads/${id}/pause`, { method: 'POST', headers: headers(false) }),
  resumeDownload: (id: string) => request<DownloadTask>(`/api/models/downloads/${id}/resume`, { method: 'POST', headers: headers(false) }),
  cancelDownload: (id: string) => request<DownloadTask>(`/api/models/downloads/${id}/cancel`, { method: 'POST', headers: headers(false) }),
  loadModel: (modelId: string, profile: string) =>
    request<Record<string, unknown>>(`/api/models/${modelId}/load`, json({ model_id: modelId, profile })),
  unloadModel: () => request<Record<string, unknown>>('/api/models/unload', { method: 'POST', headers: headers(false) }),
  deleteModel: (modelId: string) => request<{ freed_bytes: number }>(`/api/models/${modelId}`, { method: 'DELETE', headers: headers(false) }),
  verifyModel: (modelId: string) => request<{ ok: boolean; message: string }>(`/api/models/${modelId}/verify`),
  importModel: (modelId: string, sourcePath: string) =>
    request<{ status: string; message: string }>('/api/models/import', json({ model_id: modelId, source_path: sourcePath })),
  importStatus: (modelId: string) => request<{ status: string; message: string }>(`/api/models/import/${modelId}`),

  generate: (payload: GenerationPayload) => request<Job>('/api/generate', json(payload)),
  jobs: (limit = 30) => request<Job[]>(`/api/jobs?limit=${limit}`),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  cancelJob: (id: string) => request<Job>(`/api/jobs/${id}/cancel`, { method: 'POST', headers: headers(false) }),
  deleteJob: (id: string) => request<void>(`/api/jobs/${id}`, { method: 'DELETE', headers: headers(false) }),
  upload: async (file: File): Promise<UploadResult> => {
    const form = new FormData()
    form.append('file', file)
    const response = await fetch('/api/uploads', {
      method: 'POST',
      headers: headers(false),
      body: form,
    })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      throw new ApiError(body?.detail ?? 'Upload failed', response.status)
    }
    return (await response.json()) as UploadResult
  },

  tracks: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const search = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== '') search.set(key, String(value))
    })
    const query = search.toString()
    return request<TrackPage>(`/api/tracks${query ? `?${query}` : ''}`)
  },
  trackStats: () => request<{ tracks: number; duration: number; favorites: number; bytes: number }>('/api/tracks/stats'),
  track: (id: string) => request<Track>(`/api/tracks/${id}`),
  updateTrack: (id: string, patch: Partial<Pick<Track, 'title' | 'lyrics' | 'favorite' | 'genres' | 'moods'>>) =>
    request<Track>(`/api/tracks/${id}`, {
      method: 'PATCH',
      headers: headers(true),
      body: JSON.stringify(patch),
    }),
  play: (id: string) => request<Track>(`/api/tracks/${id}/play`, { method: 'POST', headers: headers(false) }),
  deleteTrack: (id: string) => request<void>(`/api/tracks/${id}`, { method: 'DELETE', headers: headers(false) }),
  waveform: (id: string) => request<{ peaks: number[]; buckets: number }>(`/api/tracks/${id}/waveform`),
  downloadUrl: (id: string, format?: string) => `/api/tracks/${id}/download${format ? `?fmt=${format}` : ''}`,

  playlists: () => request<Playlist[]>('/api/playlists'),
  playlist: (id: string) => request<PlaylistDetail>(`/api/playlists/${id}`),
  createPlaylist: (name: string, description = '') => request<PlaylistDetail>('/api/playlists', json({ name, description })),
  updatePlaylist: (id: string, patch: { name?: string; description?: string }) =>
    request<PlaylistDetail>(`/api/playlists/${id}`, {
      method: 'PATCH',
      headers: headers(true),
      body: JSON.stringify(patch),
    }),
  deletePlaylist: (id: string) => request<void>(`/api/playlists/${id}`, { method: 'DELETE', headers: headers(false) }),
  addToPlaylist: (id: string, trackId: string) =>
    request<PlaylistDetail>(`/api/playlists/${id}/tracks`, json({ track_id: trackId })),
  removeFromPlaylist: (id: string, trackId: string) =>
    request<PlaylistDetail>(`/api/playlists/${id}/tracks/${trackId}`, { method: 'DELETE', headers: headers(false) }),
  reorderPlaylist: (id: string, trackIds: string[]) =>
    request<PlaylistDetail>(`/api/playlists/${id}/order`, {
      method: 'PUT',
      headers: headers(true),
      body: JSON.stringify({ track_ids: trackIds }),
    }),

  lyrics: (search = '') => request<LyricsDocument[]>(`/api/lyrics?search=${encodeURIComponent(search)}`),
  lyricsDoc: (id: string) => request<LyricsDocument>(`/api/lyrics/${id}`),
  createLyrics: (title: string, body = '', language = 'en') =>
    request<LyricsDocument>('/api/lyrics', json({ title, body, language })),
  updateLyrics: (id: string, patch: { title?: string; body?: string; language?: string }) =>
    request<LyricsDocument>(`/api/lyrics/${id}`, {
      method: 'PATCH',
      headers: headers(true),
      body: JSON.stringify(patch),
    }),
  deleteLyrics: (id: string) => request<void>(`/api/lyrics/${id}`, { method: 'DELETE', headers: headers(false) }),
  lyricsLlmStatus: () => request<LyricsLlmStatus>('/api/lyrics/llm/status'),
  lyricsSections: () => request<{ tags: string[]; structures: Record<string, string[]> }>('/api/lyrics/sections'),
  generateLyrics: (payload: {
    topic: string
    language: string
    genres: string[]
    moods: string[]
    structure: string
    explicit: boolean
  }) => request<{ lyrics: string; title: string; model: string }>('/api/lyrics/generate', json(payload)),
  lyricsExportUrl: (id: string) => `/api/lyrics/${id}/export`,

  settings: () => request<AppSettings>('/api/settings'),
  updateSettings: (values: Record<string, unknown>) =>
    request<{ updated: Record<string, unknown>; warnings: string[]; values: Record<string, unknown> }>(
      '/api/settings',
      {
        method: 'PATCH',
        headers: headers(true),
        body: JSON.stringify({ values }),
      },
    ),
  validateModelsDir: (path: string) =>
    request<{ ok: boolean; message: string; path: string }>(
      `/api/settings/models-dir/validate?path=${encodeURIComponent(path)}`,
    ),

  toolsStatus: () => request<{ ffmpeg: boolean; formats: string[]; operations: string[] }>('/api/tools/status'),
  trimTrack: (trackId: string, start: number, end: number) =>
    request<Track>('/api/tools/trim', json({ track_id: trackId, start, end })),
  normalizeTrack: (trackId: string) =>
    request<Track>('/api/tools/normalize', json({ track_id: trackId, format: 'wav' })),
  convertTrack: (trackId: string, format: 'wav' | 'flac' | 'mp3') =>
    request<Track>('/api/tools/convert', json({ track_id: trackId, format })),
  concatTracks: (trackIds: string[], title: string) =>
    request<Track>('/api/tools/concat', json({ track_ids: trackIds, title })),
}
