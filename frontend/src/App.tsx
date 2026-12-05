import { Route, Routes } from 'react-router-dom'
import Player from './components/Player'
import Sidebar from './components/Sidebar'
import Toasts from './components/Toasts'
import Create from './pages/Create'
import Explore from './pages/Explore'
import Home from './pages/Home'
import Library from './pages/Library'
import LyricsStudio from './pages/LyricsStudio'
import Models from './pages/Models'
import PlaylistDetail from './pages/PlaylistDetail'
import Playlists from './pages/Playlists'
import Settings from './pages/Settings'

export default function App() {
  return (
    <div className="flex h-full min-h-screen">
      <Sidebar />
      <main className="relative flex-1 overflow-y-auto pb-32 lg:pl-[248px]">
        <div className="mx-auto w-full max-w-[1280px] px-5 py-6 md:px-8 md:py-8">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/create" element={<Create />} />
            <Route path="/explore" element={<Explore />} />
            <Route path="/library" element={<Library />} />
            <Route path="/playlists" element={<Playlists />} />
            <Route path="/playlists/:playlistId" element={<PlaylistDetail />} />
            <Route path="/lyrics" element={<LyricsStudio />} />
            <Route path="/models" element={<Models />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<Home />} />
          </Routes>
        </div>
      </main>
      <Player />
      <Toasts />
    </div>
  )
}
