// Alle Seiten: drei Wege in der Kopfzeile, die Tools im Kästchen. Welche Tools dort stehen und in welcher Reihenfolge, stellt jede Person selbst ein.
import {
  BookOpen, ClipboardPaste, FileDiff, FileText, ListChecks, Mail, MessageCircle, Package, PenLine, Presentation, Settings, Table2, TrendingUp,
} from 'lucide-react'

// Der Name ist auch der Titel der Seite. Die Seiten selbst werden erst geladen, wenn man sie braucht.
export const WEGE = [
  { taste: 'S', pfad: '/', name: 'Chat', icon: MessageCircle, farbe: 'start', worte: 'start assistent fragen übersicht gespräch' },
  { taste: 'W', pfad: '/aufgaben', name: 'Was steht an', icon: ListChecks, farbe: 'aufgaben', laden: () => import('./seiten/Aufgaben'), worte: 'aufgaben pendenzen todo mpt frist pm heute dringend' },
  { taste: 'R', pfad: '/trends', name: 'Trends', icon: TrendingUp, farbe: 'trends', laden: () => import('./seiten/Trends'), worte: 'neue produkte matter news hersteller radar' },
]
// kurz: Name auf der Kachel · taste: Buchstabe im offenen Kästchen (im Design «Effizient» überall) · key: so heisst das Tool beim Server (r_chat.py)
export const TOOLS = [
  { key: 'mail', taste: 'M', pfad: '/mails', name: 'Mails', icon: Mail, farbe: 'mail', laden: () => import('./seiten/Mails'), worte: 'outlook antwort posteingang anhang' },
  { key: 'preisliste', taste: 'P', pfad: '/preisliste', name: 'Preisliste umwandeln', icon: Table2, farbe: 'preisliste', laden: () => import('./seiten/Preisliste'), worte: 'pdf excel csv importtool preise einlesen angebot lieferant' },
  { key: 'vergleich', taste: 'V', pfad: '/vergleich', name: 'Preislisten vergleichen', icon: FileDiff, farbe: 'vergleich', laden: () => import('./seiten/Vergleich'), worte: 'teurer günstiger preisänderung alt neu' },
  { key: 'tabelle', taste: 'T', pfad: '/tabelle', name: 'Tabelle in Excel', icon: ClipboardPaste, farbe: 'tabelle', laden: () => import('./seiten/TabelleExcel'), worte: 'kopieren einfügen mail strg v' },
  { key: 'artikel', taste: 'A', pfad: '/artikel', name: 'Artikel eröffnen', icon: Package, farbe: 'artikel', laden: () => import('./seiten/Artikel'), worte: 'navision erfassungsjournal datenblatt eröffnung vorlage artikel kreditor titel beschreibung neu' },
  { key: 'praesentation', taste: 'F', pfad: '/praesentation', name: 'Präsentation erstellen', kurz: 'Präsentation', icon: Presentation, farbe: 'praesentation', laden: () => import('./seiten/Praesentation'), worte: 'powerpoint pptx folien jahresgespräch diagramm' },
  { key: 'pdf', taste: 'D', pfad: '/pdf', name: 'PDF erstellen', icon: FileText, farbe: 'pdf', laden: () => import('./seiten/Pdf'), worte: 'pdf zusammenfügen bericht dokument drucken bilder seiten' },
  { key: 'wissen', taste: 'Q', pfad: '/wissen', name: 'Dokumente fragen', icon: BookOpen, farbe: 'wissen', laden: () => import('./seiten/Wissen'), worte: 'wissen konditionen datenblätter suchen prozess' },
  { key: 'einstellungen', taste: 'E', pfad: '/einstellungen', name: 'Einstellungen', icon: Settings, farbe: 'einstellungen', laden: () => import('./seiten/Einstellungen'), fest: true,
    worte: 'name firma pms kürzel zuständigkeit herstellercode ki gedächtnis merken memory notizen gelerntes schrift anzeige aussehen design farbe profil person kästchen startseite logo' },
]
export const ALLE_SEITEN = [...WEGE, ...TOOLS]

// Zeichen und Farbe eines Ergebnisses im Chat
const ANDERE = { aufgaben: WEGE[1], trends: WEGE[2], text: { name: 'Text', icon: PenLine, farbe: 'praesentation' } }
export const toolFuer = (key) => TOOLS.find((t) => t.key === key) || ANDERE[key] || ANDERE.text

// Kästchen nach Wunsch: eigene Reihenfolge, Ausgeblendete separat. Die Einstellungen bleiben immer da.
export function toolsFuer({ folge = [], aus = [] }) {
  const platz = (s) => { const i = folge.indexOf(s.pfad); return i < 0 ? 100 + TOOLS.indexOf(s) : i }
  const alle = [...TOOLS].sort((a, b) => platz(a) - platz(b))
  return { da: alle.filter((s) => s.fest || !aus.includes(s.pfad)), weitere: alle.filter((s) => !s.fest && aus.includes(s.pfad)), alle }
}

// Seite schon laden, wenn der Zeiger darüber ist – beim Klick ist sie dann da und erscheint im selben Bild
export const fertig = new Map()                          // Pfad -> geladene Seite
export const holen = (s) => s.laden().then((m) => { fertig.set(s.pfad, m.default); return m })
export const vorladen = (pfad) => { const s = ALLE_SEITEN.find((x) => x.pfad === pfad); if (s?.laden && !fertig.has(pfad)) holen(s).catch(() => {}) }
