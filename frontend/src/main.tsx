import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { EventsProvider } from './lib/events'
import { PlayerProvider } from './lib/player'
import { ToastProvider } from './lib/toast'
import './index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <EventsProvider>
          <PlayerProvider>
            <App />
          </PlayerProvider>
        </EventsProvider>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
)
