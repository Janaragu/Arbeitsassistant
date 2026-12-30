// Das Gespräch mit dem Assistenten. Es liegt ausserhalb von React: Es läuft beim Seitenwechsel weiter, und andere Seiten
// («Was steht an», Mails, Trends) können einen Auftrag hineingeben. Was der Server liefert, steht in web/r_chat.py.
import { useSyncExternalStore } from 'react'
import { get, herunterladen, hochladen, pdfLaden, post, tokenLaden } from './api'
import { aussehenWaehlen } from './profil'

const SPEICHER = 'gespraech', GROSS = 120000
const LEER = { id: '', verlauf: [], arbeit: null, anhang: [], satz: '', wahl: [], tafel: null, text: '', ungelesen: false }
const lesen = () => { try { return JSON.parse(sessionStorage.getItem(SPEICHER) || 'null') } catch (e) { return null } }

const alt = lesen()
let stand = { ...LEER, ...(alt && { id: alt.id, verlauf: alt.verlauf || [], tafel: alt.tafel ?? null, text: alt.text || '' }) }
let nr = stand.verlauf.reduce((m, x) => Math.max(m, x.nr), 0)
let lauf = 0                                             // zählt mit: Antworten auf Abgebrochenes und alte Gespräche fallen weg
let letzter = null                                       // letzter Auftrag, für «Nochmals versuchen»
const schlange = []                                      // Aufträge von anderen Seiten, während hier noch gearbeitet wird
let kette = Promise.resolve()                            // Dateien nacheinander hochladen: Alle sollen ins selbe Gespräch
const hoerer = new Set()
let uhr = null

// Im Browser gemerkt, damit nach dem Neuladen alles noch da ist. Grosse Ergebnisse holt die Seite dann beim Server nach.
const sichern = () => {
  clearTimeout(uhr)
  uhr = setTimeout(() => {
    const verlauf = stand.verlauf.slice(-30).map((m) => {
      const { ergebnis: e } = m
      return e && !e.nachladen && JSON.stringify(e).length > GROSS ? { ...m, ergebnis: { id: e.id, art: e.art, titel: e.titel, unter: e.unter, werkzeug: e.werkzeug, nachladen: true } } : m
    })
    try { sessionStorage.setItem(SPEICHER, JSON.stringify({ id: stand.id, verlauf, tafel: stand.tafel, text: stand.text, auftrag: stand.arbeit?.auftrag })) } catch (e) { /* voll: dann eben ohne */ }
  }, 300)
}
const setzen = (neu) => { stand = { ...stand, ...neu }; hoerer.forEach((f) => f()); sichern() }
const abo = (f) => { hoerer.add(f); return () => hoerer.delete(f) }
export const useGespraech = () => useSyncExternalStore(abo, () => stand)
export const useArbeitet = () => useSyncExternalStore(abo, () => (stand.arbeit ? 'arbeitet' : stand.ungelesen ? 'neu' : ''))
export const gespraechJetzt = () => stand

export const textSetzen = (text) => setzen({ text })
export const tafelZeigen = (n) => setzen({ tafel: n })
export const gelesen = () => { if (stand.ungelesen) setzen({ ungelesen: false }) }
let sichtbar = 0                                         // ist die Chat-Seite gerade offen?
export const chatOffen = () => { sichtbar += 1; gelesen(); return () => { sichtbar -= 1 } }

// ---------------------------------------------------------------------------
//  Dateien
// ---------------------------------------------------------------------------
// Was in das Fenster gefallen ist: Dateien, auch aus einem ganzen Ordner (höchstens 60)
export async function dateienAus(uebertragung) {
  const eintraege = [...(uebertragung?.items || [])].filter((i) => i.kind === 'file').map((i) => i.webkitGetAsEntry?.()).filter(Boolean)
  if (!eintraege.some((e) => e.isDirectory)) return [...(uebertragung?.files || [])]
  const alle = []
  const gehen = async (e) => {
    if (alle.length >= 60) return
    if (e.isFile) { alle.push(await new Promise((ok, nein) => e.file(ok, nein))); return }
    const leser = e.createReader()
    for (;;) {
      const teil = await new Promise((ok, nein) => leser.readEntries(ok, nein))
      if (!teil.length) return
      for (const x of teil) if (!x.name.startsWith('.')) await gehen(x)
    }
  }
  for (const e of eintraege) await gehen(e)
  return alle
}

export function dateienNehmen(liste) {
  const dateien = [...liste]
  if (!dateien.length) return
  const meine = dateien.map((f) => ({ s: ++nr, name: f.name, laeuft: true })), schluessel = new Set(meine.map((m) => m.s)), lauf0 = lauf
  setzen({ anhang: [...stand.anhang, ...meine], satz: '', wahl: [] })
  // Statt der Platzhalter kommen die erkannten Dateien (aus einem ZIP können es mehrere sein)
  const einsetzen = (neu, rest = {}) => {
    const i = stand.anhang.findIndex((x) => schluessel.has(x.s))
    if (i < 0) return
    const l = stand.anhang.filter((x) => !schluessel.has(x.s))
    l.splice(i, 0, ...neu)
    setzen({ anhang: l, ...rest })
  }
  const fertig = kette.then(async () => {
    try {
      const a = await hochladen('/chat/dateien', { gespraech: stand.id, dateien })
      if (lauf0 !== lauf && !stand.arbeit) return []
      setzen({ id: a.gespraech })
      const r = await warten(a)
      const neu = r.dateien.map((d) => ({ s: ++nr, ...d }))
      const allein = stand.anhang.every((x) => schluessel.has(x.s))
      einsetzen(neu, { satz: r.satz, wahl: r.wahl })
      if (r.erwartet && allein && !stand.text.trim() && !stand.arbeit && lauf0 === lauf) senden()      // danach hat der Assistent gefragt: gleich weiter
      return neu
    } catch (e) {
      const neu = meine.map((m) => ({ s: m.s, name: m.name, fehler: e.message }))
      einsetzen(neu)
      return neu
    }
  })
  kette = fertig.catch(() => {})
  meine.forEach((m) => { m.fertig = fertig })
}

export function anhangWeg(s) {
  const anhang = stand.anhang.filter((x) => x.s !== s)
  setzen({ anhang, ...(anhang.length ? {} : { satz: '', wahl: [] }) })
}

// ---------------------------------------------------------------------------
//  Auftrag abschicken und verfolgen
// ---------------------------------------------------------------------------
const schlaf = (ms) => new Promise((ok) => setTimeout(ok, ms))
async function warten(auftrag, melden) {
  let a = auftrag, pause = 90
  while (a.laeuft) {
    await schlaf(pause)
    pause = Math.min(a.zwischen?.text ? 260 : 600, pause * 1.45)
    a = await get(`/auftrag/${a.id}`)
    if (a.laeuft) melden?.(a)
  }
  if (a.fehler) throw new Error(a.fehler)
  return a.ergebnis
}

async function antwortHolen(auftrag, meiner) {
  const n = await warten(auftrag, (a) => { if (meiner === lauf) setzen({ arbeit: { ...stand.arbeit, auftrag: a.id, text: a.text, anteil: a.anteil, zwischen: a.zwischen } }) })
  if (meiner !== lauf) return
  const m = { ...n, nr: ++nr, ich: true }
  setzen({ id: n.gespraech || stand.id, verlauf: [...stand.verlauf, m], arbeit: null, ungelesen: !sichtbar, ...(m.ergebnis ? { tafel: m.nr } : {}) })
  if (n.aktion?.art === 'aussehen') aussehenWaehlen(n.aktion.werte)
  if (n.aktion?.art === 'laden') laden(n.aktion.download).catch(() => {})
  if (n.geaendert) for (const e of ['aufgaben-geaendert', 'aufgaben-neu-laden']) window.dispatchEvent(new Event(e))
  naechster()
}
const naechster = () => { if (!stand.arbeit && schlange.length) senden(schlange.shift()) }

const gescheitert = (e, meiner) => {
  if (meiner !== lauf) return
  setzen({ arbeit: null, ungelesen: !sichtbar, verlauf: [...stand.verlauf, { nr: ++nr, ich: true, kopf: 'Das hat nicht geklappt.', text: e.message, knoepfe: [{ name: 'Nochmals versuchen', haupt: true, nochmals: true }], mails: [], aufgaben: [] }] })
  naechster()
}

/** Text abschicken oder einen Knopf ausführen.
 *  name: was als deine Nachricht im Gespräch steht (Knöpfe) · aktion {werkzeug, dateien, verweise, werte} · tabelle {html, text} · dateien: nur zum Anzeigen [{name, art}] */
export async function senden({ text, name = '', aktion = null, tabelle = null, dateien = null } = {}) {
  if (stand.arbeit) return
  const t = (text ?? (aktion ? '' : stand.text)).trim(), dabei = aktion && !aktion.mitAnhang ? [] : stand.anhang
  if (!t && !aktion && !tabelle && !dabei.length) return
  const meiner = ++lauf
  setzen({
    verlauf: [...stand.verlauf, { nr: ++nr, du: true, text: name || t, tabelle: !!tabelle, dateien: dateien || dabei.map((d) => ({ name: d.name, art: d.art })) }],
    arbeit: { text: dabei.some((d) => d.laeuft) ? 'Ich lese die Datei' : '', anteil: 0, zwischen: null, start: Date.now() },
    ...(dabei.length || !aktion ? { anhang: [], satz: '', wahl: [] } : {}), ...(text === undefined && !aktion ? { text: '' } : aktion?.mitAnhang ? { text: '' } : {}),
  })
  try {
    const erkannt = (await Promise.all([...new Set(dabei.map((d) => d.fertig || Promise.resolve([d])))])).flat()
    if (meiner !== lauf) return
    const ids = erkannt.filter((d) => d.id && !d.fehler).map((d) => d.id)
    if (erkannt.length && !ids.length && !t) throw new Error(erkannt[0].fehler || 'Die Datei lässt sich nicht lesen.')
    const { mitAnhang, ...rest } = aktion || {}
    letzter = { text: t, dateien: aktion ? [] : ids, tabelle, aktion: aktion && { ...rest, dateien: mitAnhang ? ids : rest.dateien || [] } }
    await antwortHolen(await post('/chat/senden', { gespraech: stand.id, ...letzter }), meiner)
  } catch (e) { gescheitert(e, meiner) }
}

export async function nochmals() {
  if (stand.arbeit || !letzter) return
  const meiner = ++lauf
  setzen({ arbeit: { text: '', anteil: 0, zwischen: null, start: Date.now() } })
  try { await antwortHolen(await post('/chat/senden', { gespraech: stand.id, ...letzter }), meiner) } catch (e) { gescheitert(e, meiner) }
}

export function abbrechen() {
  const a = stand.arbeit
  if (!a) return
  lauf += 1
  if (a.auftrag) post(`/auftrag/${a.auftrag}/abbrechen`).catch(() => {})
  setzen({ arbeit: null, verlauf: [...stand.verlauf, { nr: ++nr, ich: true, kopf: '', text: 'Abgebrochen.', knoepfe: [], mails: [], aufgaben: [] }] })
}

export function neuesGespraech() {
  if (stand.arbeit?.auftrag) post(`/auftrag/${stand.arbeit.auftrag}/abbrechen`).catch(() => {})
  lauf += 1; letzter = null; kette = Promise.resolve(); schlange.length = 0
  setzen({ ...LEER })
}
window.addEventListener('person-gewechselt', neuesGespraech)

// Auftrag von einer anderen Seite: Der Chat öffnet sich und arbeitet gleich los (oder sobald er mit dem Bisherigen fertig ist)
export function auftragGeben(navigate, { name, werkzeug, verweise = [], werte = {}, dateien }) {
  navigate('/')
  const auftrag = { name, dateien, aktion: { werkzeug, verweise, werte } }
  if (stand.arbeit) schlange.push(auftrag); else senden(auftrag)
}

// ---------------------------------------------------------------------------
//  Ergebnis: herunterladen, nach dem Neuladen nachholen
// ---------------------------------------------------------------------------
export async function laden(d) {
  if (d.art === 'pdf') return pdfLaden(d.token, d.name)
  if (d.art === 'folien') return herunterladen('/praesentation/datei', { token: d.token, art: d.form }, d.name)
  if (d.art === 'pdf_bauen') { const r = await post(d.pfad, d.daten); return pdfLaden(r.token, r.name || d.name) }
  return tokenLaden(d.token, d.name)
}

export async function ergebnisNachladen(n) {
  const m = stand.verlauf.find((x) => x.nr === n)
  if (!m?.ergebnis?.nachladen) return
  try {
    const e = await get(`/chat/ergebnis/${m.ergebnis.id}`)
    setzen({ verlauf: stand.verlauf.map((x) => (x.nr === n ? { ...x, ergebnis: e } : x)) })
  } catch (f) {
    setzen({ verlauf: stand.verlauf.map((x) => (x.nr === n ? { ...x, ergebnis: { ...x.ergebnis, nachladen: false, weg: f.message } } : x)) })
  }
}

// Neu geladen, während der Assistent noch arbeitete: weiter zuschauen
if (alt?.auftrag) {
  const meiner = ++lauf
  stand = { ...stand, arbeit: { auftrag: alt.auftrag, text: '', anteil: 0, zwischen: null, start: Date.now() } }
  get(`/auftrag/${alt.auftrag}`).then((a) => antwortHolen(a, meiner)).catch(() => { if (meiner === lauf) setzen({ arbeit: null }) })
}
