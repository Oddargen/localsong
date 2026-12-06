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
import { usePlayer } from './lib/player'

export default function App() {
  const { current } = usePlayer()

  return (
    <div className="min-h-screen">
      <Sidebar />
      <main
        className={`overflow-y-auto transition-[padding] duration-200 lg:pl-[236px] ${
          current ? 'pb-44' : 'pb-20'
        }`}
      >
        <div className="mx-auto w-full max-w-[1180px] px-5 py-8 md:px-10 md:py-12">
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
