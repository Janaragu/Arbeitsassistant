// Das persönliche Profil: Aussehen, Menü, Startseite, PMs, PowerPoint/PDF und Assistent – jede Person stellt alles für sich ein.
// Gespeichert auf dem Server (gilt in jedem Browser dieses Laptops), mit einer Kopie im Browser, damit beim Start nichts aufblitzt.
import { useCallback, useSyncExternalStore } from 'react'
import { User } from 'lucide-react'
import { get, personId, personSetzen } from './api'
import { toene } from './farben'

export const FARBEN = ['#0E7490', '#1D4ED8', '#6D3FD1', '#B4236E', '#C2183C', '#B4530A', '#15803D', '#475569']
const STANDARD = {
  aussehen: { thema: 'auto', akzent: '#0E7490', hintergrund: 'fluss', effekte: 'voll', glas: 55, ecken: 'rund', dichte: 'normal', schriftart: 'manrope', schrift: 'normal', kontrast: 'normal', bewegung: 'normal' },
  menue: { folge: [], aus: [], art: 'breit' },
  start: { folge: ['heute', 'woche', 'mails', 'warten'], seite: '/', chips: [] },
  ausgabe: { vorlage: '', farbe: '', schrift: '', zahlen: 'genau', diagramme: 'genau', groesse: 'normal', seitenzahl: true, fusszeile: '', autor: '', sofort: true },
  arbeit: { pms: [], liste: 'importtool' },
  assistent: { antwort: 'normal', gruss: '' },
}
const SPEICHER = 'profil-stand', VORAB = 'aussehen-vorab'
const lesen = (k) => { try { return JSON.parse(localStorage.getItem(k) || 'null') } catch (e) { return null } }
const schreiben = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch (e) { /* egal */ } }
const voll = (e) => Object.fromEntries(Object.entries(STANDARD).map(([b, w]) => [b, { ...w, ...(e?.[b] || {}) }]))

// Früher standen Hell/Dunkel, Schriftgrösse, Kontrast und Bewegung nur im Browser: einmal ins Profil übernehmen
function altes() {
  const a = {}
  for (const k of ['thema', 'schrift', 'kontrast', 'bewegung']) { try { const v = localStorage.getItem(k); if (v && v !== STANDARD.aussehen[k]) a[k] = v } catch (e) { /* egal */ } }
  return a
}

const gemerkt = lesen(SPEICHER)
let stand = { id: personId(), name: '', rolle: 'pma', profile: [], logo: false, bild: false, ...gemerkt, einstellungen: voll(gemerkt?.einstellungen || { aussehen: altes() }), geladen: false }
const hoerer = new Set()
const melden = () => hoerer.forEach((f) => f())
const setzen = (neu) => { stand = { ...stand, ...neu }; schreiben(SPEICHER, { ...stand, geladen: undefined }); melden() }

// ---------------------------------------------------------------------------
//  Aussehen anwenden
// ---------------------------------------------------------------------------
const hell = window.matchMedia?.('(prefers-color-scheme: light)'), ruhe = window.matchMedia?.('(prefers-reduced-motion: reduce)')
const windowsHell = () => hell?.matches
export const themaAufloesen = (t) => (t === 'auto' ? (windowsHell() ? 'hell' : 'dunkel') : t)
let wasserFarben = null
export const farbenJetzt = () => wasserFarben
export const wenigBewegung = () => document.documentElement.dataset.bewegung === 'wenig' || document.documentElement.dataset.effekte === 'aus'
  || !!ruhe?.matches

export function aussehenAnwenden() {
  const { aussehen: a, menue } = stand.einstellungen
  const bild = a.hintergrund === 'bild' && stand.bild
  const regeln = {}, farben = {}
  for (const t of ['hell', 'dunkel']) {
    const x = toene({ akzent: a.akzent, thema: t, glas: a.glas, kontrast: a.kontrast === 'stark', ohneGlas: a.effekte === 'aus', bild })
    farben[t] = x.farben
    regeln[t] = `html:root{${Object.entries(x.css).map(([k, v]) => `${k}:${v}`).join(';')}${bild ? `;--bild:url("/api/profile/${stand.id}/bild/hintergrund?v=${stand.bildStand || 1}")` : ''}}`
  }
  const thema = themaAufloesen(a.thema), d = document.documentElement.dataset
  const daten = { schrift: a.schrift, kontrast: a.kontrast, bewegung: a.bewegung, hintergrund: a.hintergrund === 'bild' && !bild ? 'fluss' : a.hintergrund, effekte: a.effekte, ecken: a.ecken, dichte: a.dichte, schriftart: a.schriftart, menue: menue.art }
  Object.assign(d, daten, { thema })
  window.platzSetzen?.()                               // index.html: Menü als schmale Leiste, wenn selbst so gewählt oder das Fenster schmal ist
  let el = document.getElementById('aussehen')
  if (!el) { el = document.createElement('style'); el.id = 'aussehen'; document.head.appendChild(el) }
  if (el.textContent !== regeln[thema]) el.textContent = regeln[thema]
  wasserFarben = farben[thema]
  schreiben(VORAB, { thema: a.thema, daten, ...regeln })
  if (a.schriftart === 'atkinson') import('./atkinson')
  window.dispatchEvent(new Event('aussehen'))
}
hell?.addEventListener('change', () => { if (stand.einstellungen.aussehen.thema === 'auto') { aussehenAnwenden(); melden() } })

// ---------------------------------------------------------------------------
//  Laden, ändern, wechseln
// ---------------------------------------------------------------------------
let offen = {}, uhr = null
const senden = (extra = {}) => {
  clearTimeout(uhr); uhr = null
  if (!Object.keys(offen).length || !stand.id) return Promise.resolve()
  const einstellungen = offen; offen = {}
  return fetch(`/api/profile/${stand.id}`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Profil': stand.id }, body: JSON.stringify({ einstellungen }), ...extra }).catch(() => {})
}
window.addEventListener('pagehide', () => senden({ keepalive: true }))

function uebernehmen(p) {
  personSetzen(p.aktiv)
  const einstellungen = voll(p.einstellungen)
  for (const [b, w] of Object.entries(offen)) Object.assign(einstellungen[b], w)      // was gerade noch gespeichert wird, gilt schon
  setzen({ id: p.aktiv, name: p.name, rolle: p.rolle, profile: p.profile, logo: p.logo, bild: p.bild, rollen: p.rollen, einstellungen, geladen: true })
  aussehenAnwenden()
}

export async function profilLaden() {
  const erstes = !gemerkt && !stand.geladen
  const p = await get('/profile')
  uebernehmen(p)
  const alt = erstes ? altes() : {}
  if (Object.keys(alt).length) profilAendern('aussehen', alt)
  return p
}

// Eine Einstellung ändern: gilt sofort, gespeichert wird kurz danach (beim Ziehen am Regler nicht bei jedem Schritt)
export function profilAendern(block, werte) {
  offen[block] = { ...offen[block], ...werte }
  setzen({ einstellungen: { ...stand.einstellungen, [block]: { ...stand.einstellungen[block], ...werte } } })
  if (block === 'aussehen' || block === 'menue') aussehenAnwenden()
  clearTimeout(uhr); uhr = setTimeout(senden, 350)
}
export const profilZuruecksetzen = (block, felder) => profilAendern(block, Object.fromEntries((felder || Object.keys(STANDARD[block])).map((k) => [k, STANDARD[block][k]])))
export const standard = (block) => STANDARD[block]
export const profilUebernehmen = uebernehmen
export function bildNeu() { setzen({ bildStand: Date.now() }); return profilLaden() }

export async function profilWechseln(id) {
  await senden()
  personSetzen(id)
  try { ['pm', 'bereich', 'quelle'].forEach((k) => localStorage.removeItem(`aufgaben_filter_${k}`)) } catch (e) { /* egal */ }
  setzen({ id })
  await profilLaden()
  window.dispatchEvent(new Event('person-gewechselt'))
}

const abo = (f) => { hoerer.add(f); return () => hoerer.delete(f) }
export const useProfil = () => useSyncExternalStore(abo, () => stand)
export const profilJetzt = () => stand

// Ein Block der Einstellungen mit seiner Ändern-Funktion: const [aussehen, setzen] = useEinstellung('aussehen')
export function useEinstellung(block) {
  const p = useProfil()
  return [p.einstellungen[block], useCallback((werte) => profilAendern(block, werte), [block])]
}

export const kuerzel = (name) => (name || '').split(/\s+/).filter(Boolean).slice(0, 2).map((x) => x[0]).join('').toUpperCase() || '?'
export function Person({ p, gross }) {
  return <span className={`person ${gross ? 'gross' : ''}`} style={{ '--p': p.akzent }} aria-hidden="true">{!p.name || /^(Mein|Dein) Profil$/.test(p.name) ? <User size={gross ? 26 : 18} /> : kuerzel(p.name)}</span>
}
