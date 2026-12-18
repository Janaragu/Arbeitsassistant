// Verbindung zum lokalen Python-Server (gleiche Adresse, alles unter /api)

async function antwortLesen(r) {
  if (r.ok) {
    const typ = r.headers.get('content-type') || ''
    return typ.includes('application/json') ? r.json() : r
  }
  let text = `Fehler ${r.status}`
  try {
    const j = await r.json()
    if (j.detail) text = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
  } catch (e) { /* kein JSON */ }
  throw new Error(text)
}

export async function get(pfad) {
  return antwortLesen(await fetch(`/api${pfad}`))
}

export async function post(pfad, daten = {}) {
  return antwortLesen(await fetch(`/api${pfad}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten),
  }))
}

export async function del(pfad) {
  return antwortLesen(await fetch(`/api${pfad}`, { method: 'DELETE' }))
}

// Dateien hochladen: felder = { name: Wert | File | File[] }
export async function hochladen(pfad, felder) {
  const fd = new FormData()
  for (const [k, v] of Object.entries(felder)) {
    if (v === undefined || v === null) continue
    if (Array.isArray(v)) v.forEach((x) => fd.append(k, x))
    else fd.append(k, v)
  }
  return antwortLesen(await fetch(`/api${pfad}`, { method: 'POST', body: fd }))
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
  const m = cd.match(/filename\*=UTF-8''([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ersatz
}

// Datei vom Server holen (POST mit JSON) und speichern
export async function herunterladen(pfad, daten, ersatzName = 'datei') {
  const r = await fetch(`/api${pfad}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten),
  })
  if (!r.ok) await antwortLesen(r)
  speichernAls(await r.blob(), dateiname(r, ersatzName))
}

// Fertige Datei über Token holen (z.B. Präsentation, Excel aus dem Assistenten)
export async function tokenLaden(token, name) {
  const r = await fetch(`/api/download/${token}`)
  if (!r.ok) await antwortLesen(r)
  speichernAls(await r.blob(), dateiname(r, name))
}

export function linkHerunterladen(pfad) {
  const a = document.createElement('a')
  a.href = `/api${pfad}`
  document.body.appendChild(a)
  a.click()
  a.remove()
}

// Hintergrund-Auftrag abfragen, bis er fertig ist
export async function aufWarten(auftrag, beiFortschritt) {
  let a = auftrag
  while (a.laeuft) {
    await new Promise((ok) => setTimeout(ok, 800))
    a = await get(`/auftrag/${a.id}`)
    beiFortschritt?.(a)
  }
  if (a.fehler) throw new Error(a.fehler)
  return a.ergebnis
}
