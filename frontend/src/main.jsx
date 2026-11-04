import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import Panel from './Panel.jsx'

const mountNode = document.getElementById('panel-root')
// dataset.pacienteId siempre es un string (así funcionan los atributos
// data-* del DOM). No hace falta convertirlo a número: Panel solo lo
// usa para montar URLs ("/api/pacientes/" + pacienteId + "/panel/"),
// nunca para comparar o hacer cuentas con él.
const pacienteId = mountNode.dataset.pacienteId

createRoot(mountNode).render(
  <StrictMode>
    <Panel pacienteId={pacienteId} />
  </StrictMode>,
)
