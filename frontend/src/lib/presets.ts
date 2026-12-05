export const GENRES = [
  'Pop',
  'Rock',
  'Hip-hop',
  'Rap',
  'EDM',
  'Classical',
  'Jazz',
  'Lo-fi',
  'Ambient',
  'Cinematic',
  'Metal',
  'Folk',
  'Country',
  'R&B',
  'Acoustic',
  'Electronic',
  'Orchestral',
  'Synthwave',
  'Blues',
  'Reggae',
]

export const MOODS = [
  'Energetic',
  'Emotional',
  'Melancholic',
  'Uplifting',
  'Dark',
  'Dreamy',
  'Aggressive',
  'Romantic',
  'Nostalgic',
  'Epic',
  'Playful',
  'Calm',
  'Tense',
  'Hopeful',
]

export const LANGUAGES: { value: string; label: string }[] = [
  { value: 'en', label: 'English' },
  { value: 'es', label: 'Spanish' },
  { value: 'fr', label: 'French' },
  { value: 'de', label: 'German' },
  { value: 'it', label: 'Italian' },
  { value: 'pt', label: 'Portuguese' },
  { value: 'ja', label: 'Japanese' },
  { value: 'ko', label: 'Korean' },
  { value: 'zh', label: 'Chinese' },
  { value: 'hi', label: 'Hindi' },
  { value: 'ar', label: 'Arabic' },
  { value: 'ru', label: 'Russian' },
  { value: 'bn', label: 'Bengali' },
]

export const VOCAL_STYLES = [
  'Female lead',
  'Male lead',
  'Duet',
  'Choir',
  'Whispered',
  'Powerful belt',
  'Soft breathy',
  'Rap flow',
  'Falsetto',
]

export const VOCAL_GENDERS = [
  { value: '', label: 'Any' },
  { value: 'female', label: 'Female' },
  { value: 'male', label: 'Male' },
  { value: 'duet', label: 'Duet' },
]

export const KEYS = [
  '',
  'C Major',
  'G Major',
  'D Major',
  'A Major',
  'E Major',
  'F Major',
  'Bb Major',
  'A Minor',
  'E Minor',
  'B Minor',
  'F# Minor',
  'C Minor',
  'G Minor',
  'D Minor',
]

export const SONG_SECTIONS = [
  '[Intro]',
  '[Verse 1]',
  '[Pre-Chorus]',
  '[Chorus]',
  '[Verse 2]',
  '[Bridge]',
  '[Final Chorus]',
  '[Outro]',
]

export const PROMPT_EXAMPLES = [
  'An emotional cinematic pop song with powerful female vocals, orchestral strings, atmospheric synths and a dramatic chorus.',
  'Dusty lo-fi hip-hop with vinyl crackle, warm Rhodes chords, lazy swing drums and a mellow bassline.',
  'Driving synthwave at 110 BPM with analog arpeggios, gated drums and a nostalgic 80s mix.',
  'Intimate acoustic folk with fingerpicked guitar, soft male harmonies and a close, dry vocal.',
  'Epic orchestral trailer cue that builds from solo cello to full brass and choir.',
]

export const MODE_INFO: Record<string, { title: string; blurb: string }> = {
  simple: {
    title: 'Simple',
    blurb: 'Describe the song in plain language and let the model handle the rest.',
  },
  custom: {
    title: 'Custom song',
    blurb: 'Your lyrics, genre, mood, structure and vocal direction.',
  },
  instrumental: {
    title: 'Instrumental',
    blurb: 'No vocals - pure arrangement.',
  },
  continue: {
    title: 'Continue',
    blurb: 'Extend an existing track from the library.',
  },
  variation: {
    title: 'Variation',
    blurb: 'Re-imagine a track with the same style and a new seed.',
  },
  cover: {
    title: 'Cover',
    blurb: 'Restyle an uploaded recording or an existing track.',
  },
}
