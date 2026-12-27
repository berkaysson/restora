import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { connectToDesktopBackend, isDesktop } from './api/client'
import { StartupScreen } from './components/StartupScreen'

const root = createRoot(document.getElementById('root')!)

async function start() {
  if (isDesktop()) {
    document.documentElement.setAttribute(
      'data-theme',
      localStorage.getItem('theme') || 'nord',
    )
    root.render(<StartupScreen />)
    try {
      await connectToDesktopBackend()
    } catch (error) {
      root.render(<StartupScreen error={String(error)} />)
      return
    }
  }
  root.render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}

start()
