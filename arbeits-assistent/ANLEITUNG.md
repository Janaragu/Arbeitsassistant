# Arbeits-Assistent (lokal)

Die App startet mit der **Übersicht**: Status der lokalen KI und der Muster-Präsentation sowie
Kacheln für alle Werkzeuge. Links in der Seitenleiste umschalten:

- **Preislisten → Excel:** Lieferanten-Preislisten und Angebote (PDF) in eine saubere Excel umwandeln.
- **Jahresgespräch-Präsentation:** ausgefüllte Eingabe-Excel hochladen, fertige PowerPoint herunterladen.

Hell- oder Dunkelmodus: Menü oben rechts (⋮) → Settings → Theme.

Alles läuft auf deinem Laptop, keine Daten gehen ins Internet.

## Einrichten (einmalig)

1. **Python** installieren (python.org, Häkchen bei «Add python.exe to PATH»).
2. **Ollama** installieren: https://ollama.com/download → Windows. Die App startet danach im Hintergrund.
3. In diesem Ordner ein Terminal öffnen (VS Code: Terminal → Neues Terminal) und ausführen:

   ```
   pip install -r requirements.txt
   ollama pull qwen2.5:3b
   ollama pull qwen2.5:7b
   ```

   Die Modelle sind ca. 1.9 GB und 4.7 GB gross, der Download dauert eine Weile.

## Starten

Doppelklick auf **start.bat**. Der Browser öffnet sich mit dem Tool (http://localhost:8501).
Beenden: das schwarze Fenster schliessen.

## Ablauf Preislisten

1. PDF hochladen.
2. **Spaltenzuordnung prüfen.** Die KI schlägt vor, welche PDF-Spalte zu Artikelnummer, EAN, Preis usw. gehört.
   Ist etwas falsch, korrigierst du es direkt im Auswahlfeld.
3. **Ergebnis prüfen.** Gelbe Zeilen haben einen Hinweis (z.B. ungültige EAN, Preis «auf Anfrage», doppelte Artikelnummer).
4. **Excel herunterladen.** Blätter: «Artikel» (bereinigt), «Ausgelassen» (Zwischentitel usw.), «Rohdaten» (wie im PDF).

## Gut zu wissen

- Ohne laufendes Ollama funktioniert das Tool trotzdem, dann mit Stichwort-Regeln statt KI.
- Zuordnung: Eindeutige Spaltennamen (Pos, E-Nr, Rabatt …) und erkennbare Inhalte (EAN, E-Nr, «36%»)
  ordnen die Regeln sofort zu. Die KI wird nur für die übrigen, unklaren Spalten gefragt.
- Angebote/Rechnungen mit mehrzeiligen Artikeln (z.B. Sonepar: Bezeichnung über 2 Zeilen, darunter
  «E-Nr / Artikel-Nr / Warengruppe») werden zu einer Zeile pro Artikel zusammengefasst.
- Steht kein Einkaufspreis in der PDF, wird er pro Stück berechnet: Nettobetrag ÷ Menge,
  sonst Bruttopreis ÷ Preiseinheit × (1 − Rabatt). Übertrag, Total, MwSt usw. landen in «Ausgelassen».
- PDFs ohne erkennbare Tabelle: Die KI liest die Artikel direkt aus dem Text (langsamer, Ergebnis genau prüfen).
- Eingescannte PDFs (nur Bilder) gehen nicht. Beim Lieferanten eine digitale Version anfordern.
- Zielspalten ändern: oben in `kern.py` bei `ZIELSPALTEN`.

## Lokale KI (Modellwahl)

Alle KI-Aufrufe laufen über `ki.py`. Es wählt automatisch:

- **qwen2.5:3b** (klein, schnell) für einfache Aufgaben: Spalten zuordnen, Mails einordnen.
- **qwen2.5:7b** (gross, genauer) für anspruchsvolle: Antwortentwürfe, Artikel aus PDF-Text, Datenblätter.
- Ist zu wenig Arbeitsspeicher frei, wird das kleine Modell genommen. Fehlt ein Modell oder gibt es
  einen Fehler, wird das andere versucht, sonst arbeitet das Tool mit Regeln weiter.

In der Seitenleiste unter **KI-Einstellungen**: Modell manuell wählen, «Entladen nach X Minuten»
(Standard 1, gibt den Arbeitsspeicher wieder frei), maximale CPU-Kerne, Zuordnung Aufgabe → Modell.
Darunter steht, welches Modell zuletzt verwendet wurde. Gespeichert wird in `daten/einstellungen.json`
(nur lokal, nicht im Git).

## Ablauf Jahresgespräch

1. Beim ersten Mal die Steffen-Präsentation als Muster hochladen und **«Als Standard-Muster speichern»** klicken
   (landet in `vorlagen/Jahresgespraech_Muster.pptx`). Danach nicht mehr nötig.
2. Ausgefüllte Eingabe-Excel hochladen.
3. Optional Bilder hochladen (Logo, Screenshots). Die Dateinamen müssen genau so heissen wie in der Excel.
   Die Tabelle zeigt, welche Bilder erwartet werden und welche fehlen. Fehlende Bilder werden zu Platzhaltern.
4. **«Präsentation erstellen»** → PowerPoint herunterladen.

Das Script `jahresgespraech_generator.py` funktioniert weiterhin auch allein im Terminal.
