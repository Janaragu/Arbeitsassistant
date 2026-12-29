// Alle Seiten des Menüs (auch für die Suche)
import {
  BookOpen, ClipboardPaste, FileDiff, Home, ListChecks, Mail, Package, Presentation, Settings, Table2, TrendingUp,
} from 'lucide-react'

// Der Name im Menü ist auch der Titel der Seite
export const SEITEN = [
  { pfad: '/', name: 'Start', icon: Home, farbe: 'start', worte: 'übersicht heute dringend kalender woche' },
  { gruppe: 'Tagesgeschäft' },
  { pfad: '/mails', name: 'Mails', icon: Mail, farbe: 'mail', worte: 'outlook antwort posteingang anhang' },
  { pfad: '/aufgaben', name: 'Was steht an', icon: ListChecks, farbe: 'aufgaben', worte: 'aufgaben pendenzen todo mpt frist pm' },
  { gruppe: 'Werkzeuge' },
  { pfad: '/preisliste', name: 'Preisliste umwandeln', icon: Table2, farbe: 'preisliste', worte: 'pdf excel csv importtool preise einlesen angebot lieferant' },
  { pfad: '/vergleich', name: 'Preislisten vergleichen', icon: FileDiff, farbe: 'vergleich', worte: 'teurer günstiger preisänderung alt neu' },
  { pfad: '/tabelle', name: 'Tabelle → Excel', icon: ClipboardPaste, farbe: 'tabelle', worte: 'kopieren einfügen mail strg v' },
  { pfad: '/artikel', name: 'Artikel eröffnen', icon: Package, farbe: 'artikel', worte: 'navision erfassungsjournal datenblatt eröffnung vorlage artikel kreditor titel beschreibung neu' },
  { pfad: '/praesentation', name: 'Präsentation erstellen', icon: Presentation, farbe: 'praesentation', worte: 'powerpoint pptx folien jahresgespräch' },
  { pfad: '/wissen', name: 'Dokumente fragen', icon: BookOpen, farbe: 'wissen', worte: 'wissen konditionen datenblätter suchen prozess' },
  { pfad: '/trends', name: 'Trend-Radar', icon: TrendingUp, farbe: 'trends', worte: 'neue produkte matter news hersteller' },
]
export const EINSTELLUNGEN = { pfad: '/einstellungen', name: 'Einstellungen', icon: Settings, farbe: 'einstellungen', worte: 'name firma pms kürzel zuständigkeit herstellercode ki gedächtnis merken memory notizen gelerntes schrift anzeige' }
