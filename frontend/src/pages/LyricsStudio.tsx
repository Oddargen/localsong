import {
  Check,
  Clipboard,
  Download,
  FileText,
  Plus,
  Sparkles,
  Trash2,
  Wand2,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ConfirmDialog, EmptyState, Spinner } from '../components/primitives'
import { api } from '../lib/api'
import { relativeTime } from '../lib/format'
import { GENRES, LANGUAGES, MOODS, SONG_SECTIONS } from '../lib/presets'
import { useToast } from '../lib/toast'
import type { LyricsDocument, LyricsLlmStatus } from '../lib/types'

const STRUCTURES = [
  { value: 'standard', label: 'Standard' },
  { value: 'short', label: 'Short' },
  { value: 'pop', label: 'Pop' },
  { value: 'rap', label: 'Rap' },
  { value: 'ballad', label: 'Ballad' },
]

export default function LyricsStudio() {
  const { push } = useToast()
  const navigate = useNavigate()
  const [documents, setDocuments] = useState<LyricsDocument[]>([])
  const [current, setCurrent] = useState<LyricsDocument | null>(null)
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [language, setLanguage] = useState('en')
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<LyricsDocument | null>(null)
  const [copied, setCopied] = useState(false)
  const [llm, setLlm] = useState<LyricsLlmStatus | null>(null)

  const [generatorOpen, setGeneratorOpen] = useState(false)
  const [topic, setTopic] = useState('')
  const [genres, setGenres] = useState<string[]>([])
  const [moods, setMoods] = useState<string[]>([])
  const [structure, setStructure] = useState('standard')
  const [explicit, setExplicit] = useState(false)
  const [generating, setGenerating] = useState(false)

  const loadDocs = () => {
    api
      .lyrics()
      .then(setDocuments)
      .catch(() => push('Could not load lyrics', 'error'))
  }

  useEffect(() => {
    loadDocs()
    api.lyricsLlmStatus().then(setLlm).catch(() => undefined)
  }, [push])

  const openDocument = (document: LyricsDocument) => {
    if (dirty && !window.confirm('Discard unsaved changes?')) return
    setCurrent(document)
    setTitle(document.title)
    setBody(document.body)
    setLanguage(document.language)
    setDirty(false)
  }

  const newDocument = () => {
    if (dirty && !window.confirm('Discard unsaved changes?')) return
    setCurrent(null)
    setTitle('Untitled lyrics')
    setBody('[Verse 1]\n\n\n[Chorus]\n')
    setLanguage('en')
    setDirty(true)
  }

  const save = async () => {
    setSaving(true)
    try {
      if (current) {
        const updated = await api.updateLyrics(current.id, { title, body, language })
        setCurrent(updated)
        setDirty(false)
        loadDocs()
        push('Lyrics saved', 'success')
      } else {
        const created = await api.createLyrics(title || 'Untitled lyrics', body, language)
        setCurrent(created)
        setDirty(false)
        loadDocs()
        push('Lyrics saved', 'success')
      }
    } catch (error) {
      push(error instanceof Error ? error.message : 'Save failed', 'error')
    } finally {
      setSaving(false)
    }
  }

  const remove = async () => {
    if (!pendingDelete) return
    try {
      await api.deleteLyrics(pendingDelete.id)
      if (current?.id === pendingDelete.id) {
        setCurrent(null)
        setTitle('')
        setBody('')
      }
      loadDocs()
      push('Lyrics deleted', 'success')
      setPendingDelete(null)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Delete failed', 'error')
    }
  }

  const insert = (text: string) => {
    setBody((value) => `${value.trimEnd()}\n\n${text}\n`)
    setDirty(true)
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(body)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      push('Clipboard is not available in this browser context', 'error')
    }
  }

  const generate = async () => {
    if (!topic.trim()) {
      push('Describe what the song is about.', 'error')
      return
    }
    setGenerating(true)
    try {
      const result = await api.generateLyrics({
        topic: topic.trim(),
        language,
        genres,
        moods,
        structure,
        explicit,
      })
      if (dirty && !window.confirm('Replace the current lyrics with the generated text?')) return
      setBody(result.lyrics)
      if (!current) setTitle(result.title || topic.slice(0, 60))
      setDirty(true)
      push(`Generated with ${result.model} (local)`, 'success')
      setGeneratorOpen(false)
    } catch (error) {
      push(error instanceof Error ? error.message : 'Generation failed', 'error')
    } finally {
      setGenerating(false)
    }
  }

  const useInStudio = () => {
    try {
      const stored = window.localStorage.getItem('localsong.draft')
      const draft = stored ? JSON.parse(stored) : {}
      window.localStorage.setItem(
        'localsong.draft',
        JSON.stringify({ ...draft, mode: 'custom', lyrics: body, title }),
      )
      navigate('/create')
    } catch {
      push('Could not hand the lyrics over to the studio', 'error')
    }
  }

  const wordCount = useMemo(() => body.trim().split(/\s+/).filter(Boolean).length, [body])

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-haze-100">Lyrics studio</h1>
          <p className="mt-1 text-sm text-haze-400">
            Write with section tags the models understand. Works with no LLM installed.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" className="btn-ghost text-xs" onClick={newDocument}>
            <Plus size={13} /> New
          </button>
          <button type="button" className="btn-primary text-xs" onClick={save} disabled={saving}>
            {saving ? <Spinner size={13} /> : <Check size={13} />} Save
          </button>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
        <aside className="space-y-2">
          <div className="panel-flat max-h-[420px] overflow-y-auto p-1.5">
            {documents.length ? (
              documents.map((document) => (
                <button
                  key={document.id}
                  type="button"
                  onClick={() => openDocument(document)}
                  className={`mb-0.5 flex w-full items-start justify-between gap-2 rounded-lg px-2.5 py-2 text-left transition-colors ${
                    current?.id === document.id ? 'bg-white/10' : 'hover:bg-white/5'
                  }`}
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-haze-200">{document.title}</p>
                    <p className="text-[10px] text-haze-600">{relativeTime(document.updated_at)}</p>
                  </div>
                  <span
                    role="button"
                    tabIndex={0}
                    aria-label={`Delete ${document.title}`}
                    onClick={(event) => {
                      event.stopPropagation()
                      setPendingDelete(document)
                    }}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter') {
                        event.stopPropagation()
                        setPendingDelete(document)
                      }
                    }}
                    className="rounded p-1 text-haze-600 hover:text-ember-400"
                  >
                    <Trash2 size={12} />
                  </span>
                </button>
              ))
            ) : (
              <p className="px-2 py-6 text-center text-[11px] text-haze-600">
                No saved lyrics yet.
              </p>
            )}
          </div>

          <div className="panel-flat p-3 text-[11px] leading-relaxed text-haze-500">
            <p className="mb-1 flex items-center gap-1.5 font-medium text-haze-300">
              <Wand2 size={12} /> Local lyric generation
            </p>
            {llm?.ready ? (
              <p className="text-emerald-300/90">Ready · {llm.model_path.split(/[\\/]/).pop()}</p>
            ) : (
              <p>{llm?.message ?? 'Checking…'}</p>
            )}
            <button
              type="button"
              className="btn-ghost mt-2 w-full text-[11px]"
              onClick={() => setGeneratorOpen((value) => !value)}
              disabled={!llm?.ready}
            >
              <Sparkles size={12} /> Generate lyrics
            </button>
          </div>
        </aside>

        <div className="space-y-3">
          <div className="panel p-4">
            <div className="flex flex-wrap items-center gap-2">
              <input
                className="input flex-1 min-w-[180px] font-medium"
                value={title}
                onChange={(event) => {
                  setTitle(event.target.value)
                  setDirty(true)
                }}
                placeholder="Song title"
                aria-label="Lyrics title"
              />
              <select
                className="input w-auto"
                value={language}
                onChange={(event) => {
                  setLanguage(event.target.value)
                  setDirty(true)
                }}
                aria-label="Lyrics language"
              >
                {LANGUAGES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-3 flex flex-wrap gap-1">
              {SONG_SECTIONS.map((section) => (
                <button
                  key={section}
                  type="button"
                  className="chip text-[10px]"
                  onClick={() => insert(section)}
                >
                  {section.replace(/[[\]]/g, '')}
                </button>
              ))}
            </div>

            <textarea
              className="input mt-3 min-h-[360px] resize-y font-mono text-[13px] leading-relaxed"
              value={body}
              onChange={(event) => {
                setBody(event.target.value)
                setDirty(true)
              }}
              placeholder={'[Verse 1]\nCity lights are burning low\n…\n\n[Chorus]\n…'}
              aria-label="Lyrics body"
              spellCheck={false}
            />

            <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-haze-500">
              <span>{wordCount} words</span>
              <span>·</span>
              <span>{dirty ? 'Unsaved changes' : 'Saved'}</span>
              <div className="ml-auto flex flex-wrap gap-1.5">
                <button type="button" className="btn-quiet text-[11px]" onClick={copy}>
                  {copied ? <Check size={12} /> : <Clipboard size={12} />} Copy
                </button>
                <a
                  className="btn-quiet text-[11px]"
                  href={current ? api.lyricsExportUrl(current.id) : undefined}
                  download
                  aria-disabled={!current}
                  onClick={(event) => {
                    if (!current) {
                      event.preventDefault()
                      push('Save the lyrics before exporting.', 'info')
                    }
                  }}
                >
                  <Download size={12} /> Export .txt
                </a>
                <button
                  type="button"
                  className="btn-ghost text-[11px]"
                  onClick={useInStudio}
                  disabled={!body.trim()}
                >
                  <FileText size={12} /> Use in studio
                </button>
              </div>
            </div>
          </div>

          {generatorOpen ? (
            <div className="panel p-4">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-medium text-haze-200">
                <Sparkles size={14} /> Generate lyrics locally
              </h2>
              <div className="space-y-3">
                <div>
                  <label className="label" htmlFor="topic">
                    What is the song about?
                  </label>
                  <textarea
                    id="topic"
                    className="input min-h-[70px]"
                    value={topic}
                    onChange={(event) => setTopic(event.target.value)}
                    placeholder="Leaving a small town at 19 with the windows down and no plan."
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="label" htmlFor="structure">
                      Structure
                    </label>
                    <select
                      id="structure"
                      className="input"
                      value={structure}
                      onChange={(event) => setStructure(event.target.value)}
                    >
                      {STRUCTURES.map((item) => (
                        <option key={item.value} value={item.value}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-end">
                    <label className="flex items-center gap-2 text-xs text-haze-400">
                      <input
                        type="checkbox"
                        checked={explicit}
                        onChange={(event) => setExplicit(event.target.checked)}
                        className="h-4 w-4 rounded border-white/20 bg-ink-900 accent-aurora-500"
                      />
                      Allow explicit language
                    </label>
                  </div>
                </div>

                <div>
                  <span className="label">Genres</span>
                  <div className="flex flex-wrap gap-1">
                    {GENRES.slice(0, 12).map((genre) => (
                      <button
                        key={genre}
                        type="button"
                        className={`chip text-[10px] ${genres.includes(genre) ? 'chip-on' : ''}`}
                        onClick={() =>
                          setGenres((current) =>
                            current.includes(genre)
                              ? current.filter((item) => item !== genre)
                              : [...current, genre],
                          )
                        }
                      >
                        {genre}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <span className="label">Moods</span>
                  <div className="flex flex-wrap gap-1">
                    {MOODS.slice(0, 10).map((mood) => (
                      <button
                        key={mood}
                        type="button"
                        className={`chip text-[10px] ${moods.includes(mood) ? 'chip-on' : ''}`}
                        onClick={() =>
                          setMoods((current) =>
                            current.includes(mood)
                              ? current.filter((item) => item !== mood)
                              : [...current, mood],
                          )
                        }
                      >
                        {mood}
                      </button>
                    ))}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-primary w-full text-sm"
                  onClick={generate}
                  disabled={generating}
                >
                  {generating ? <Spinner size={14} /> : <Sparkles size={14} />}
                  {generating ? 'Writing locally…' : 'Generate lyrics'}
                </button>
              </div>
            </div>
          ) : null}

          {!documents.length && !current ? (
            <EmptyState
              icon={<FileText size={22} />}
              title="Start a new lyric sheet"
              description="Section tags like [Verse 1] and [Chorus] are read directly by ACE-Step, HeartMuLa and YuE2, so structure the song the way you want it sung."
            />
          ) : null}
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(pendingDelete)}
        title={`Delete "${pendingDelete?.title ?? ''}"?`}
        description="The lyrics document is removed from the local database."
        onConfirm={remove}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  )
}
