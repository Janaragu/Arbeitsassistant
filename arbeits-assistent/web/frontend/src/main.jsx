import React, { Suspense, lazy, useState } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import '@fontsource-variable/manrope'
import './styles.css'
import { aussehenAnwenden, profilLaden } from './profil'
import { glanzStarten } from './fluss'
import Layout from './Layout'
import Absturz from './Absturz'
import { Laedt, MeldungAnbieter } from './ui'
import { ALLE_SEITEN, fertig, holen } from './menue'
import Start from './seiten/Start'

aussehenAnwenden()                                    // aus der Kopie im Browser, noch vor dem ersten Zeichnen
profilLaden().catch(() => {})                         // und dann vom Server
glanzStarten()

// Jede Seite ist ein eigenes Paket: Der Start lädt nur, was er braucht. Den Rest holt sich das Tool danach in Ruhe.
const seiten = ALLE_SEITEN.filter((s) => s.laden).map((s) => ({ pfad: s.pfad, Spaeter: lazy(() => holen(s)) }))
function Seite({ pfad, Spaeter }) {
  const [Da] = useState(() => fertig.get(pfad) || null)         // schon geladen: ohne Umweg zeichnen
  return Da ? <Da /> : <Suspense fallback={<Laedt />}><Spaeter /></Suspense>
}
const inRuhe = window.requestIdleCallback || ((f) => setTimeout(f, 1200))
window.addEventListener('load', () => setTimeout(() => {
  const rest = ALLE_SEITEN.filter((s) => s.laden)
  const naechste = () => { const s = rest.shift(); if (s) (fertig.has(s.pfad) ? Promise.resolve() : holen(s)).catch(() => {}).finally(() => inRuhe(naechste)) }
  inRuhe(naechste)
}, 900))

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <Absturz>
      <MeldungAnbieter>
        <BrowserRouter future={{ v7_startTransition: false, v7_relativeSplatPath: true }}>
          <Routes>
            <Route element={<Layout />}>
              <Route path="/" element={<Start />} />
              {seiten.map((s) => <Route key={s.pfad} path={s.pfad} element={<Seite key={s.pfad} {...s} />} />)}
              <Route path="/gelerntes" element={<Navigate to="/einstellungen?bereich=gelerntes" replace />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </MeldungAnbieter>
    </Absturz>
  </React.StrictMode>,
)
