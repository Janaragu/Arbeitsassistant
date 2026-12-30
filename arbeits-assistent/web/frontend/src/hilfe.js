// «So geht's» – kurze Anleitung oben auf jeder Seite, in einfachen Worten
export default {
  mails: {
    schritte: [
      ['Mails holen', 'Beim ersten Mal «Mails holen», danach genügt oben «Aktualisieren». Gelesen wird direkt aus Outlook.'],
      ['Sehen, wo du dran bist', 'Unter «Du bist dran» stehen nur die Mails, bei denen du etwas tun musst.'],
      ['Antwort vorschlagen lassen', 'Der Assistent schreibt einen Vorschlag. Du prüfst ihn und sendest ihn selbst in Outlook.'],
    ],
    tipp: 'Gesendet wird nie etwas automatisch. Mit «Automatisch prüfen» schaut der Assistent alle paar Stunden selbst nach.',
  },
  aufgaben: {
    schritte: [
      ['Von oben nach unten arbeiten', 'Zuoberst steht, was überfällig oder heute fällig ist.'],
      ['Abhaken', 'Klick auf den Kreis links, wenn etwas erledigt ist. Vertippt? «Rückgängig» holt es zurück.'],
      ['Öffnen und ändern', 'Klick auf eine Zeile: Text, Frist und PM ändern oder einen Screenshot anhängen.'],
    ],
    tipp: 'Aufgaben kommen aus deinen Mails, aus dem MPT und von dir selbst. Links kannst du nach PM oder Bereich filtern.',
  },
  preisliste: {
    schritte: [
      ['Preisliste wählen', 'Zieh das PDF oder die Excel vom Lieferanten auf die Fläche. Auch lange PDFs mit vielen Seiten gehen.'],
      ['Kurz prüfen', 'Schau die Zeilen im Reiter «Zu prüfen» an – dort fehlt etwas oder eine Nummer stimmt nicht.'],
      ['Datei wählen', 'CSV für das ImportTool, Excel für neue Artikel in Navision oder eine saubere Liste.'],
    ],
    tipp: 'Korrigierst du die Spalten einmal, merke ich mir das für diesen Lieferanten.',
  },
  vergleich: {
    schritte: [
      ['Alte und neue Liste wählen', 'PDF oder Excel – auch gemischt.'],
      ['Unterschiede ansehen', 'Teurer, günstiger, neu und weggefallen – je in einem eigenen Reiter.'],
      ['Excel herunterladen', 'Mit einem Blatt «Zu ändern»: genau das, was im System angepasst werden muss.'],
    ],
  },
  tabelle: {
    schritte: [
      ['Tabelle kopieren', 'In der Mail die ganze Tabelle markieren und Strg + C drücken.'],
      ['Hier einfügen', 'Auf dieser Seite Strg + V drücken. Die Tabelle erscheint sofort.'],
      ['Excel herunterladen', 'Preise werden zu Zahlen, Artikelnummern und EAN bleiben, wie sie sind.'],
    ],
  },
  artikel: {
    schritte: [
      ['Dateien wählen', 'Die Preisliste vom Lieferanten und, wenn du hast, die Datenblätter.'],
      ['Angaben ergänzen', 'Vorlage-Artikel und Kreditorennr. einmal eintragen – sie gelten für alle. Lücken sind in der Tabelle gelb.'],
      ['Excel für Navision herunterladen', 'Im Artikelerfassungsjournal importieren, prüfen lassen und mit F11 anlegen.'],
    ],
    tipp: 'Nummer und Nummer 2 bleiben immer leer, die vergibt Navision. Kreditorennr. und Vorlage-Artikel merke ich mir pro Lieferant.',
  },
  praesentation: {
    schritte: [
      ['Zahlen geben', 'Eine Excel hineinziehen, eine Tabelle einfügen, Stichworte schreiben oder das Jahresgespräch hier ausfüllen.'],
      ['Folien anschauen', 'Du siehst die echten Folien. Ein Klick darauf öffnet sie: Titel, Diagrammart und Spalten lassen sich ändern.'],
      ['Herunterladen', 'Als PowerPoint mit bearbeitbaren Diagrammen, als PDF oder als Bericht zum Lesen.'],
    ],
    tipp: 'Nach dem Erstellen vergleicht der Assistent jede Zahl auf den Folien mit deiner Datei. In den Notizen jeder Folie steht, woher die Zahlen kommen.',
  },
  pdf: {
    schritte: [
      ['Bausteine sammeln', 'Dateien hineinziehen, Text schreiben oder Kopiertes mit Strg + V einfügen.'],
      ['Reihenfolge ziehen', 'Von PDFs kannst du einzelne Seiten nehmen, zu Tabellen ein Diagramm dazugeben.'],
      ['PDF herunterladen', 'Rechts siehst du jede Seite genau so, wie sie im PDF steht.'],
    ],
    tipp: 'Farbe, Logo und Fusszeile stellst du einmal unter Einstellungen › PowerPoint und PDF ein.',
  },
  wissen: {
    schritte: [
      ['Dokumente hinzufügen', 'Datenblätter, Konditionen, Abläufe – als PDF, Word, Excel oder PowerPoint.'],
      ['Frage stellen', 'Ganz normal fragen, zum Beispiel: «Welche Zahlungsbedingungen hat Lumina?»'],
      ['Quelle prüfen', 'Unter der Antwort siehst du, aus welchem Dokument sie stammt.'],
    ],
    tipp: 'Die Dokumente bleiben auf diesem Laptop.',
  },
  trends: {
    schritte: [
      ['Aktualisieren', 'Der Assistent liest Fachseiten und die Liste neuer Smart-Home-Geräte.'],
      ['Durchsehen', 'Unter «Für deine PMs» stehen nur Neuheiten zu Themen, die ein PM betreut. Auf jeder Karte steht, warum.'],
      ['Vormerken', 'Ein Klick legt beim PM die Aufgabe «Trend prüfen» an.'],
    ],
    tipp: 'Falscher PM? Ändere ihn auf der Karte – mit einem Klick gleich für das ganze Thema. Es werden nur öffentliche Seiten gelesen, aus der Firma wird nichts gesendet.',
  },
}
