import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import '@fontsource-variable/manrope'
import './styles.css'
import Layout from './Layout'
import Absturz from './Absturz'
import { AnzeigeAnbieter } from './anzeige'
import { MeldungAnbieter } from './ui'
import Start from './seiten/Start'
import Mails from './seiten/Mails'
import Aufgaben from './seiten/Aufgaben'
import Preisliste from './seiten/Preisliste'
import Vergleich from './seiten/Vergleich'
import Artikel from './seiten/Artikel'
import Praesentation from './seiten/Praesentation'
import Wissen from './seiten/Wissen'
import Trends from './seiten/Trends'
import TabelleExcel from './seiten/TabelleExcel'
import Einstellungen from './seiten/Einstellungen'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <Absturz>
      <AnzeigeAnbieter>
        <MeldungAnbieter>
          <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <Routes>
              <Route element={<Layout />}>
                <Route path="/" element={<Start />} />
                <Route path="/mails" element={<Mails />} />
                <Route path="/aufgaben" element={<Aufgaben />} />
                <Route path="/preisliste" element={<Preisliste />} />
                <Route path="/vergleich" element={<Vergleich />} />
                <Route path="/tabelle" element={<TabelleExcel />} />
                <Route path="/artikel" element={<Artikel />} />
                <Route path="/praesentation" element={<Praesentation />} />
                <Route path="/wissen" element={<Wissen />} />
                <Route path="/trends" element={<Trends />} />
                <Route path="/einstellungen" element={<Einstellungen />} />
                <Route path="/gelerntes" element={<Navigate to="/einstellungen?bereich=gelerntes" replace />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </MeldungAnbieter>
      </AnzeigeAnbieter>
    </Absturz>
  </React.StrictMode>,
)
