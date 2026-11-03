import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import Panel from './Panel.jsx'

const mountNode = document.getElementById('panel-root')
const pacienteId = mountNode.dataset.pacienteId

createRoot(mountNode).render(
  <StrictMode>
    <Panel pacienteId={pacienteId} />
  </StrictMode>,
)
