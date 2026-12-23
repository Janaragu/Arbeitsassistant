import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import '@fontsource-variable/manrope'
import './styles.css'
import Layout from './Layout'
import { MeldungAnbieter } from './ui'
import Start from './seiten/Start'
import Mails from './seiten/Mails'
import Aufgaben from './seiten/Aufgaben'
import Preisliste from './seiten/Preisliste'
import Vergleich from './seiten/Vergleich'
import Artikel from './seiten/Artikel'
import Praesentation from './seiten/Praesentation'
import Wissen from './seiten/Wissen'
import Gelerntes from './seiten/Gelerntes'
import Trends from './seiten/Trends'
import TabelleExcel from './seiten/TabelleExcel'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <MeldungAnbieter>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Start />} />
            <Route path="/mails" element={<Mails />} />
            <Route path="/aufgaben" element={<Aufgaben />} />
            <Route path="/preisliste" element={<Preisliste />} />
            <Route path="/vergleich" element={<Vergleich />} />
            <Route path="/artikel" element={<Artikel />} />
            <Route path="/praesentation" element={<Praesentation />} />
            <Route path="/wissen" element={<Wissen />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/tabelle" element={<TabelleExcel />} />
            <Route path="/gelerntes" element={<Gelerntes />} />
            <Route path="*" element={<Start />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </MeldungAnbieter>
  </React.StrictMode>,
)
