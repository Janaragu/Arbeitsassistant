// Etwas an ein Tool weitergeben: die Seite öffnet sich gleich mit der Datei oder dem Ergebnis
import { bleibtSetzen } from './bleibt'

const setzen = (vorne, werte) => { for (const [k, w] of Object.entries(werte)) bleibtSetzen(`${vorne}-${k}`, w) }

// Liste an «Artikel eröffnen» (ganz oder nur bestimmte Zeilen, z.B. die neuen aus dem Vergleich), dazu bei Bedarf Datenblätter
export function artikelEroeffnen(navigate, info, auswahl = null, nur = null, blaetter = [], alle = {}) {
  setzen('artikel', { blaetter: blaetter || [], preisdatei: info && { name: info.name }, preisinfo: info, preisauswahl: auswahl, ohne: null, korrekturen: {}, texte: {}, erg: null,
    geladen: false, alle: alle || {}, aenderungen: {}, abgewaehlt: [], nur, zeilen: null, sicht: 'navision' })
  navigate('/artikel')
}

// Schon gelesene Liste (aus dem Chat oder aus einer Mail) auf der Seite «Preisliste umwandeln» zeigen
export function preislisteOeffnen(navigate, info) {
  setzen('preisliste', { datei: { name: info.name }, info, auswahl: null, erg: null, geladen: '', nummer: null })
  navigate('/preisliste')
}

export function vergleichOeffnen(navigate, { infos, auswahl }) {
  setzen('vergleich', { dateien: { alt: { name: infos.alt.name }, neu: { name: infos.neu.name } }, infos, auswahl, erg: null, geladen: false })
  navigate('/vergleich')
}

export function folienOeffnen(navigate, p) {
  if (p.art === 'jg') bleibtSetzen('jg-daten', { daten: p.daten, dateien: {} })
  else setzen('folien', { stand: { id: p.id, name: p.name, plan: p.plan, teile: p.teile, hinweise: p.hinweise, vorlage: p.vorlage || '', stil: null, erg: null } })
  bleibtSetzen('folien-weg', p.art)
  navigate('/praesentation')
}

// «Genauer ansehen» im Chat: s kommt vom Server (r_chat.py)
export function seiteOeffnen(navigate, s) {
  if (s.pfad) navigate(s.pfad)
  else if (s.art === 'preisliste') preislisteOeffnen(navigate, s.liste)
  else if (s.art === 'artikel') artikelEroeffnen(navigate, s.liste, s.auswahl, s.nur, s.blaetter, s.alle)
  else if (s.art === 'vergleich') vergleichOeffnen(navigate, s)
  else if (s.art === 'praesentation') folienOeffnen(navigate, s.plan)
}
