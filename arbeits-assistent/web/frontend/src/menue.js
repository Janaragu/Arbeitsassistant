// Alle Seiten des Menüs (auch für die Suche). Reihenfolge und Sichtbarkeit stellt jede Person selbst ein (Profil).
import {
  BookOpen, ClipboardPaste, FileDiff, FileText, Home, ListChecks, Mail, Package, Presentation, Settings, Table2, TrendingUp,
} from 'lucide-react'

// Der Name im Menü ist auch der Titel der Seite. Die Seiten selbst werden erst geladen, wenn man sie braucht.
export const SEITEN = [
  { pfad: '/', name: 'Start', icon: Home, farbe: 'start', worte: 'übersicht heute dringend kalender woche' },
  { gruppe: 'Tagesgeschäft', kurz: 'tag' },
  { pfad: '/mails', name: 'Mails', icon: Mail, farbe: 'mail', gruppeVon: 'tag', laden: () => import('./seiten/Mails'), worte: 'outlook antwort posteingang anhang' },
  { pfad: '/aufgaben', name: 'Was steht an', icon: ListChecks, farbe: 'aufgaben', gruppeVon: 'tag', laden: () => import('./seiten/Aufgaben'), worte: 'aufgaben pendenzen todo mpt frist pm' },
  { gruppe: 'Werkzeuge', kurz: 'werk' },
  { pfad: '/preisliste', name: 'Preisliste umwandeln', icon: Table2, farbe: 'preisliste', gruppeVon: 'werk', laden: () => import('./seiten/Preisliste'), worte: 'pdf excel csv importtool preise einlesen angebot lieferant' },
  { pfad: '/vergleich', name: 'Preislisten vergleichen', icon: FileDiff, farbe: 'vergleich', gruppeVon: 'werk', laden: () => import('./seiten/Vergleich'), worte: 'teurer günstiger preisänderung alt neu' },
  { pfad: '/tabelle', name: 'Tabelle → Excel', icon: ClipboardPaste, farbe: 'tabelle', gruppeVon: 'werk', laden: () => import('./seiten/TabelleExcel'), worte: 'kopieren einfügen mail strg v' },
  { pfad: '/artikel', name: 'Artikel eröffnen', icon: Package, farbe: 'artikel', gruppeVon: 'werk', laden: () => import('./seiten/Artikel'), worte: 'navision erfassungsjournal datenblatt eröffnung vorlage artikel kreditor titel beschreibung neu' },
  { pfad: '/praesentation', name: 'Präsentation erstellen', icon: Presentation, farbe: 'praesentation', gruppeVon: 'werk', laden: () => import('./seiten/Praesentation'), worte: 'powerpoint pptx folien jahresgespräch diagramm' },
  { pfad: '/pdf', name: 'PDF erstellen', icon: FileText, farbe: 'pdf', gruppeVon: 'werk', laden: () => import('./seiten/Pdf'), worte: 'pdf zusammenfügen bericht dokument drucken bilder seiten' },
  { pfad: '/wissen', name: 'Dokumente fragen', icon: BookOpen, farbe: 'wissen', gruppeVon: 'werk', laden: () => import('./seiten/Wissen'), worte: 'wissen konditionen datenblätter suchen prozess' },
  { pfad: '/trends', name: 'Trend-Radar', icon: TrendingUp, farbe: 'trends', gruppeVon: 'werk', laden: () => import('./seiten/Trends'), worte: 'neue produkte matter news hersteller' },
]
export const EINSTELLUNGEN = { pfad: '/einstellungen', name: 'Einstellungen', icon: Settings, farbe: 'einstellungen', laden: () => import('./seiten/Einstellungen'), worte: 'name firma pms kürzel zuständigkeit herstellercode ki gedächtnis merken memory notizen gelerntes schrift anzeige aussehen farbe profil person menü startseite logo' }
export const ALLE_SEITEN = [...SEITEN.filter((s) => s.pfad), EINSTELLUNGEN]

// Menü nach Wunsch: [{gruppe}, Seiten …] in eigener Reihenfolge, dazu die ausgeblendeten
export function menueFuer({ folge = [], aus = [] }) {
  const platz = (s) => { const i = folge.indexOf(s.pfad); return i < 0 ? 100 + SEITEN.indexOf(s) : i }
  const liste = SEITEN.filter((s) => s.pfad === '/')
  for (const g of SEITEN.filter((s) => s.gruppe)) {
    const drin = SEITEN.filter((s) => s.gruppeVon === g.kurz && !aus.includes(s.pfad)).sort((a, b) => platz(a) - platz(b))
    if (drin.length) liste.push(g, ...drin)
  }
  return { liste, weitere: SEITEN.filter((s) => s.pfad && aus.includes(s.pfad)) }
}
// Seite schon laden, wenn der Zeiger darüber ist – beim Klick ist sie dann da und erscheint im selben Bild
export const fertig = new Map()                          // Pfad -> geladene Seite
export const holen = (s) => s.laden().then((m) => { fertig.set(s.pfad, m.default); return m })
export const vorladen = (pfad) => { const s = ALLE_SEITEN.find((x) => x.pfad === pfad); if (s?.laden && !fertig.has(pfad)) holen(s).catch(() => {}) }
