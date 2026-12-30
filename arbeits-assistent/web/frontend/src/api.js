// Verbindung zum lokalen Python-Server (gleiche Adresse, alles unter /api)

const KEINE_VERBINDUNG = 'Das Tool antwortet nicht. Ist das schwarze Fenster (start.bat) noch offen?'

// Welche Person fragt? Steht bei jeder Anfrage in der Kopfzeile, damit der Server das richtige Profil nimmt.
let person = null
try { person = localStorage.getItem('profil') } catch (e) { /* erstes Profil */ }
export const personId = () => person
export function personSetzen(id) {
  person = id
  try { localStorage.setItem('profil', id) } catch (e) { /* egal */ }
}
export const verbindungMelden = (da) => window.dispatchEvent(new Event(da ? 'verbindung-da' : 'verbindung-weg'))

async function anfragen(pfad, optionen = {}) {
  let r
  try {
    r = await fetch(`/api${pfad}`, person ? { ...optionen, headers: { ...optionen.headers, 'X-Profil': person } } : optionen)
  } catch (e) {                                   // Server beendet oder Laptop war im Ruhezustand
    verbindungMelden(false)
    throw new Error(KEINE_VERBINDUNG)
  }
  if (r.ok) return r
  let text = `Unerwarteter Fehler (${r.status}). Bitte nochmals versuchen.`
  try {
    const j = await r.json()
    if (typeof j.detail === 'string') text = j.detail
  } catch (e) { /* kein JSON */ }
  throw new Error(text)
}

async function inhalt(r) {
  return (r.headers.get('content-type') || '').includes('application/json') ? r.json() : r
}
const json = (daten) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten) })

export const get = async (pfad) => inhalt(await anfragen(pfad))
export const post = async (pfad, daten = {}) => inhalt(await anfragen(pfad, json(daten)))
export const del = async (pfad) => inhalt(await anfragen(pfad, { method: 'DELETE' }))

// Dateien hochladen: felder = { name: Wert | File | File[] }
export async function hochladen(pfad, felder) {
  const fd = new FormData()
  for (const [k, v] of Object.entries(felder)) {
    if (v === undefined || v === null) continue
    if (Array.isArray(v)) v.forEach((x) => fd.append(k, x))
    else fd.append(k, v)
  }
  return inhalt(await anfragen(pfad, { method: 'POST', body: fd }))
}

function speichernAls(blob, name) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

function dateiname(r, ersatz) {
  const cd = r.headers.get('content-disposition') || ''
  const m = cd.match(/filename\*=(?:UTF-8|utf-8)''([^;]+)/) || cd.match(/filename="([^"]+)"/)
  return m ? decodeURIComponent(m[1]) : ersatz
}

// Datei vom Server holen (POST mit JSON) und speichern -> Dateiname
export async function herunterladen(pfad, daten, ersatzName = 'datei') {
  const r = await anfragen(pfad, json(daten))
  const name = dateiname(r, ersatzName)
  speichernAls(await r.blob(), name)
  return name
}

// Fertige Datei über Token holen (z.B. Präsentation, Excel aus dem Assistenten)
export async function tokenLaden(token, name) {
  const r = await anfragen(`/download/${token}`)
  speichernAls(await r.blob(), dateiname(r, name))
  return name
}

// Fertiges PDF speichern (alle Werkzeuge legen es zuerst als Vorschau ab)
export async function pdfLaden(token, name) {
  const r = await anfragen(`/pdf/datei/${token}`)
  speichernAls(await r.blob(), dateiname(r, name))
  return name
}

// Beispieldatei (erfundene Daten) zum Ausprobieren
export async function beispielDatei(key) {
  const r = await anfragen(`/beispiele/${key}`)
  return new File([await r.blob()], dateiname(r, `${key}.pdf`))
}

export function linkHerunterladen(pfad) {
  const a = document.createElement('a')
  a.href = `/api${pfad}`
  document.body.appendChild(a)
  a.click()
  a.remove()
}

// Hintergrund-Auftrag abfragen, bis er fertig ist (anfangs rasch, damit kurze Aufträge sofort da sind)
export async function aufWarten(auftrag, beiFortschritt) {
  let a = auftrag, pause = 120
  while (a.laeuft) {
    await new Promise((ok) => setTimeout(ok, pause))
    pause = Math.min(800, pause * 1.5)
    a = await get(`/auftrag/${a.id}`)
    beiFortschritt?.(a)
  }
  if (a.fehler) throw new Error(a.fehler)
  return a.ergebnis
}

// Preisliste (PDF, Excel, CSV) hochladen und lesen lassen
export const listeLesen = async (datei, beiFortschritt) => aufWarten(await hochladen('/tabelle/lesen', { datei }), beiFortschritt)
