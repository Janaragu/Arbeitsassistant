# Arbeits-Assistent (lokal)

Der Arbeits-Assistent ist eine **Website, die nur auf deinem Laptop läuft** (http://localhost:8502). Links im
Menü wählst du die Seite:

- **Start:** KI-Kugel, «Frag mich etwas» für alle Werkzeuge, heute fällig, du bist dran, wartet auf Antwort,
  diese Woche fällig – alles anklickbar.
- **Mails:** Outlook-Mails einordnen, Aufgaben erkennen, Anhänge auswerten, Antworten vorschlagen und das
  Antwort-Fenster in Outlook öffnen (gesendet wird nie automatisch).
- **Was steht an:** offene Aufgaben aus Mails, MPT und eigenen Einträgen – eine Liste nach Dringlichkeit, links filtern nach PM, Bereich oder Quelle.
- **Preisliste umwandeln, Preislisten vergleichen, Artikel eröffnen, Präsentation erstellen:** Dateien einfach
  auf die grosse Fläche ziehen.
- **Trend-Radar:** neue Produkte, Themen im Aufwind und neue Matter-Geräte, dem richtigen PM zugeordnet.
- **Dokumente fragen:** eigene Dokumente (Datenblätter, Preislisten, Konditionen, Abläufe) lokal fragen, mit Quellen.
- **Gelerntes:** was sich das Tool aus deinen Korrekturen gemerkt hat, dein Name für die Begrüssung.

Unten im Menü: **Dunkel / Hell** umschalten (wird gemerkt), Zustand der lokalen KI und die KI-Einstellungen.
Auf allen Seiten ausser Start gibt es unten rechts den Chat für Fragen zu Mails, Aufgaben und Dokumenten.

Alles läuft auf deinem Laptop, keine Daten gehen ins Internet.

## Einrichten (einmalig)

1. **Python** installieren (python.org, Häkchen bei «Add python.exe to PATH»).
2. **Ollama** installieren: https://ollama.com/download → Windows. Die App startet danach im Hintergrund.
3. In diesem Ordner ein Terminal öffnen (VS Code: Terminal → Neues Terminal) und ausführen:

   ```
   pip install -r requirements.txt
   ollama pull qwen2.5:3b
   ollama pull qwen2.5:7b
   ollama pull bge-m3
   ```

   Die Modelle sind ca. 1.9 GB, 4.7 GB und 1.2 GB gross, der Download dauert eine Weile.
   `bge-m3` ist nur für die Seite «Wissen» (Suche nach Bedeutung) und optional.

## Starten

Doppelklick auf **start.bat** (oder das Desktop-Symbol). Der Browser öffnet sich mit dem Tool (http://localhost:8502). Beim ersten Start nach dem Update installiert start.bat die neuen Pakete für die Website selbst (fastapi, uvicorn) – das dauert einmal kurz.

Das alte Tool (Streamlit) startet weiterhin mit **start-alt.bat** (http://localhost:8501), falls etwas auf der Website noch nicht klappt. Beide nutzen dieselben Daten.
Beenden: das schwarze Fenster schliessen. Läuft das Tool schon, öffnet ein zweiter Klick nur den Browser.

**Symbol auf dem Desktop:** einmal **Desktop-Symbol-anlegen.bat** doppelklicken. Danach liegt auf dem
Desktop «Arbeits-Assistent» mit eigenem Icon; ein Doppelklick startet das Tool, das schwarze Fenster
startet minimiert (unten in der Taskleiste). Per Rechtsklick → «An Taskleiste anheften» geht es auch in
die Taskleiste. Wurde der Ordner verschoben, das Skript nochmals ausführen.

## Startseite mit Assistent

Links ist das Menü, in Gruppen: Tagesgeschäft (Mails, Was steht an), Werkzeuge (Preisliste umwandeln,
Preislisten vergleichen, Artikel eröffnen, Präsentation erstellen, Dokumente fragen) und Einstellungen.
Neue Werkzeuge kommen einfach unter «Werkzeuge» dazu.

In der Mitte der Startseite ist der Assistent (die leuchtende Kugel). In die Leiste «Frag mich etwas»
schreibst du, was du willst, oder klickst einen der Knöpfe darunter. Der Assistent führt Schritt für
Schritt durch:

- «Erstelle eine PowerPoint» → fragt nach der Excel → fragt nach der Vorlage (eure PowerPoint-Vorlage
  hochladen, die gespeicherte nehmen oder ohne) → fertige Präsentation zum Herunterladen. Eine
  Jahresgespräch-Excel wird wie bisher verarbeitet, jede andere Tabelle kommt als Tabellen-Folien ins
  Design der Vorlage. Eine hochgeladene Vorlage kann für nächstes Mal gespeichert werden (Ordner `vorlagen/`).
- «Preisliste umwandeln» → PDF oder Excel schicken → bereinigte Excel. Mit Spalten-Prüfung und KI geht es
  genauer auf der Seite «Preisliste umwandeln».
- «Preislisten vergleichen» → alte, dann neue Liste → Vergleich als Excel.
- «Artikel eröffnen» → Datenblatt schicken → technische Daten als Tabelle.
- «Was ist heute dringend?», «Was ist für Ben offen?» → Antwort aus «Was steht an».
- «Erinnere mich: Muster an Meier senden» → neue Aufgabe in «Was steht an».
- «Was habe ich heute im Kalender?», «Termine morgen», «Meetings diese Woche» → Termine aus Outlook.
  «Was hat Ben morgen im Kalender?» geht, wenn Ben seinen Kalender in Outlook für dich freigegeben hat.
- Fragen zu Mails und zu deinen Dokumenten beantwortet der Assistent wie im Chat.

Darunter siehst du, was heute fällig ist, bei welchen Mails du dran bist, welche Mails seit mehr als zwei
Tagen auf eine Antwort warten (zum Nachfassen) und alle Fristen dieser Woche.

**Anklicken:** Jede Zeile in «Heute fällig», «Du bist dran» und «Wartet auf Antwort» und jedes Kärtchen in
«Diese Woche fällig» lässt sich anklicken. Es öffnet sich ein Fenster mit Absender, Datum, Kategorie und den
Aufgaben der Mail (Haken setzen = erledigt). «In Outlook öffnen» zeigt die Mail direkt in Outlook,
«Im Mail-Assistenten zeigen» springt zur Seite «Mails» – die Mail steht dort oben, schon aufgeklappt, mit
Verlauf, Anhängen und Antwort-Vorschlägen (falls nötig werden die Mails dafür automatisch geladen).
In «Diese Woche fällig» steht jede Mail nur einmal, auch wenn sie mehrere Aufgaben hat.
In «Was steht an» ist bei jeder Aufgabe die Mail darunter ebenfalls anklickbar (gleiches Fenster); das
Symbol :material/open_in_new: neben dem Haken öffnet die Mail direkt in Outlook.
Alle Seiten haben dieselbe grosse Ablage-Fläche: Dateien einfach hineinziehen oder klicken.

## Präsentation erstellen

Oben wählen: **Jahresgespräch** (Eingabe-Excel → 17 Folien im Muster) oder **Aus beliebiger Excel** (jede
Tabelle → Folien in einer gespeicherten Vorlage oder schlicht). Dann die Excel einfach auf die grosse Fläche
ziehen (oder klicken). Beim Jahresgespräch zeigt das Tool, welche Bilder die Excel erwartet – Logo und
Screenshots ebenfalls auf die Fläche ziehen, fehlende werden Platzhalter. Rechts siehst du vorher eine
Vorschau und nach dem Erstellen die echten Folientitel. «Neue Präsentation» fängt von vorne an.

## Ablauf Preislisten

1. PDF hochladen.
2. **Spaltenzuordnung prüfen.** Das Tool schlägt vor, welche PDF-Spalte zu Artikelnummer, EAN, Preis usw. gehört.
   Ist etwas falsch, korrigierst du es direkt im Auswahlfeld. Mit dem Lieferantennamen wird die Korrektur
   beim Herunterladen (oder mit «Zuordnung merken») als **Lieferanten-Profil** gespeichert und beim nächsten
   PDF dieses Lieferanten automatisch angewendet.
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
- **qwen2.5:7b** (gross, genauer) für anspruchsvolle: Antwortentwürfe, Artikel aus PDF-Text, Datenblätter,
  Fragen an deine Dokumente («Wissen»).
- **bge-m3** (optional) wandelt Texte für die Suche auf «Wissen» in Vektoren um (keine Antworten).
- Ist zu wenig Arbeitsspeicher frei, wird das kleine Modell genommen. Fehlt ein Modell oder gibt es
  einen Fehler, wird das andere versucht, sonst arbeitet das Tool mit Regeln weiter.

In der Seitenleiste unter **KI-Einstellungen**: Modell manuell wählen, «Entladen nach X Minuten»
(Standard 1, gibt den Arbeitsspeicher wieder frei), maximale CPU-Kerne, Zuordnung Aufgabe → Modell.
Darunter steht, welches Modell zuletzt verwendet wurde. Gespeichert wird in `daten/einstellungen.json`
(nur lokal, nicht im Git).

## Ablauf Preislisten-Vergleich

1. Alte und neue Preisliste hochladen (je PDF oder Excel). Die Spaltenzuordnung jeder Liste ist einklappbar.
2. Abgleich über Artikelnummer, sonst EAN, sonst E-Nr.
3. Kennzahlen, grösste Erhöhung/Senkung, Filter (ab X %, Erhöhungen/Senkungen, Preisfeld).
4. Excel mit den Blättern Übersicht, Preisänderungen, Neu, Weggefallen und «Zu ändern» (was im System
   angepasst werden muss).

## Screenshots an Aufgaben

In «Was steht an» hat jede Aufgabe das Bild-Symbol (neben dem Haken). Es öffnet ein Fenster, in dem du einen
Screenshot mit **Strg + V** einfügst – vorher z.B. mit **Win + Shift + S** einen Bildausschnitt machen. Bilder
kannst du auch hineinziehen oder auswählen. Auf der Karte erscheint eine kleine Vorschau, ein Klick zeigt das
Bild gross. Auch «Neue Aufgabe» nimmt gleich einen Screenshot mit. Die Bilder liegen nur auf diesem Laptop
(daten/bilder) und werden mit der Aufgabe gelöscht.

## Tabelle aus einer Mail → Excel

Steht in einer Mail eine Tabelle (kein Anhang): in Outlook die ganze Tabelle mit Überschriften markieren,
**Strg + C**, dann im Tool **Strg + V** – entweder auf der Seite «Tabelle → Excel» oder direkt im Chatbot
(bzw. im Fragefeld auf der Startseite). Das Tool erkennt Zeilen und Spalten, zeigt eine Vorschau mit kurzer
Prüfung (leere Zellen, doppelte Zeilen, Ausreisser in Zahlenspalten) und speichert eine saubere Excel-Datei.
Zahlen werden als Zahlen gespeichert («1'234.50», «CHF 12.50»), Artikelnummern, EAN und Werte mit führender
Null bleiben unverändert. Das geht genauso mit Zellen, die aus Excel oder einer Webseite kopiert wurden.
Nichts wird gespeichert oder verschickt.

## MPT einlesen

In «Was steht an» oben rechts auf **MPT einlesen** klicken. Im MPT einen Screenshot der Liste machen
(**Win + Shift + S**), am besten mit der Kopfzeile (Status, Start Datum, … Fälligkeitsdatum …), und im Fenster mit
**Strg + V** einfügen. Kopfzeile und Zeilen dürfen auch auf zwei Screenshots sein. Noch genauer: im MPT die Zeilen
markieren, Strg + C und als Text einfügen.

Das Tool liest Status, Aktionsdaten, Fälligkeitsdatum, Kanal, Gefäss, Name und PM, ergänzt abgeschnittene Begriffe
(«Lighting & Home Automatio…» → «Lighting & Home Automation») und fasst gleiche Zeilen zusammen. In der Vorschau
kannst du Fälligkeit und PM korrigieren und einzelne Einträge abwählen. Pro Eintrag entsteht eine Aufgabe
(Kachel «MPT») mit Frist = Fälligkeitsdatum und einer **Erinnerung 3 Arbeitstage vorher** (ohne Wochenenden und
Feiertage im Aargau). Ab dann steht auf der Karte «PM erinnern», und wenn das automatische Mail-Prüfen läuft,
kommt einmal eine Windows-Meldung. Liest du dieselbe Liste später nochmals ein, werden bestehende Aufgaben
aktualisiert statt doppelt angelegt. Ordnest du einen MPT-Namen einmal von Hand einem PM zu, merkt sich das Tool das.

Status im MPT: «Frei» oder «Gebucht» heisst neu – der PM muss ausfüllen, daraus wird eine Aufgabe. «Produktion» bzw.
«In Produktion» heisst, das Marketing produziert schon: Solche Einträge legt das Tool nicht an, und gibt es dazu
noch eine offene Aufgabe, wird sie beim Einlesen als erledigt markiert.

Gelesen wird mit der in Windows eingebauten Texterkennung (start.bat installiert die nötigen Python-Pakete
einmalig). Der Screenshot bleibt auf dem Laptop und wird nicht gespeichert. Klappt die Texterkennung nicht, zeigt
das Tool einen Hinweis – dann den Text-Weg (Strg + C) nehmen.

## Trend-Radar

Seite «Trend-Radar» im Menü. Beim ersten Mal «Trend-Radar einschalten». Danach liest das Tool einmal am Tag
(ab 7 Uhr, solange es läuft) und bei «Aktualisieren» öffentliche Quellen:

- Fach-News als RSS-Feeds: smarthomeassistent.de, LED professional, Matter Alpha (Liste unter «Quellen und
  Einstellungen» änderbar – eigene Feeds, z.B. von Herstellern oder Schweizer Fachseiten, mit https-Adresse ergänzen)
- die Matter-Datenbank: neu zertifizierte Lampen, Schalter, Steckdosen, Sensoren, Thermostate, Beschattung …

Auf dem Laptop wird daraus: Themen im Aufwind (mehr Meldungen in den letzten 30 Tagen als davor), neue Produkte
und neue Hersteller – zugeordnet zum PM über die Zuständigkeitsliste (Hersteller -> PM, sonst Warengruppe -> PM).
«Hersteller schon bei uns» heisst: der Hersteller steht in der Zuständigkeitsliste. «Für … vormerken» legt beim
PM die Aufgabe «Trend prüfen: …» in «Was steht an» an. «Ausblenden», wenn etwas nicht interessiert.
Auf der Startseite beantwortet der Assistent «Was gibt es Neues bei den Trends?».

Es werden nur öffentliche Seiten gelesen, nichts gesendet. Gespeichert in daten/trends.sqlite. Meldet eine Quelle
«Keine Internetverbindung», blockiert vermutlich das Firmen-Netz den Zugriff aus Python – dann die IT fragen.

## Mails bleiben nach dem Schliessen da

Einmal synchronisierte Mails bleiben stehen: Schliesst du das Tool und öffnest es wieder, zeigt die Seite «Mails»
sofort den letzten Stand («Stand vom …»), ohne neu zu laden. «Aktualisieren» holt neue Mails mit den gleichen
Einstellungen wie zuletzt; bekannte Mails gehen dabei nicht nochmals an die KI. Quelle, Postfach und Zeitraum
änderst du im Kasten darunter.

Gemerkt wird in daten/mail_stand.json nur die Liste (Betreff, Absender, Datum, Status, Einordnung) – kein
Mailtext und keine Anhänge. Den Text holt das Tool beim Aufklappen wie bisher direkt aus Outlook.

## Mails automatisch prüfen (im Hintergrund)

Auf der Seite «Mails» oben «Mails automatisch prüfen» einschalten. Solange das Tool läuft, schaut der Assistent
dann selbst in dein Postfach – Standard: beim Start und danach alle 3 Stunden zwischen 7 und 17 Uhr
(7, 10, 13, 16 Uhr, Montag bis Freitag). Takt und Uhrzeiten lassen sich dort ändern, «Jetzt prüfen» startet
sofort einen Durchgang.

Pro neuer Mail: Anhänge lesen und zusammenfassen, Mail einordnen (die Anhänge fliessen mit ein), Aufgaben
anlegen. Bei dringenden Mails, bei denen du dran bist, kommt unten rechts eine Windows-Meldung. Öffnest du
danach die Mail, sind die Anhänge schon ausgewertet. Gesendet wird nie etwas. Anhänge und ihre
Zusammenfassungen bleiben nur im Arbeitsspeicher; gespeichert wird wie bisher nur die Einordnung.

Damit das Tool beim Anmelden von selbst startet: Windows-Taste + R, `shell:startup` eingeben, Enter, und die
Desktop-Verknüpfung «Arbeits-Assistent» in den geöffneten Ordner kopieren.

## Mail-Assistent und «Was steht an»

1. Quelle **Outlook** (klassisches Outlook, über COM, nichts geht ins Internet) oder **Dateien** (.eml, .msg, .txt).
2. **Team-Postfach** wählen (einmalig, wird gemerkt): eingebundene Postfächer erscheinen in der Liste. Fehlt
   eures, «Anderes Postfach» wählen und die Adresse eingeben (braucht Leserechte). Mails erscheinen dann in
   zwei Reitern: **Mein Postfach** und **Team-Postfach**.
3. Zeitraum wählen, «Mails laden». Die Mails sind nach wenigen Sekunden da (zuerst mit Regeln eingeordnet).
   Die lokale KI ordnet danach **im Hintergrund** ein – du kannst schon arbeiten, die Liste aktualisiert sich.
   Die KI bekommt nur Mails, bei denen es sich lohnt: Newsletter/Automails und bereits beantwortete oder
   weitergeleitete Mails ordnen die Regeln ein (bei Bedarf «Mit KI einordnen» pro Mail). Zitierte frühere
   Mails, Signaturen und Disclaimer werden vorher abgeschnitten. Unten auf der Seite steht, wie lange
   welcher Schritt gedauert hat.
4. **Ganzer Mailverlauf:** Mehrere Nachrichten zum selben Thema werden zu einem Verlauf gebündelt. Die KI liest
   den ganzen Verlauf (frühere Mails, deine bzw. die Team-Antworten aus «Gesendete Elemente», die neueste
   Mail; fehlt etwas, den in der Mail zitierten Verlauf) und bestimmt:
   - **Kategorie** nach dem Thema: WEP/Wareneingangsproblem, Artikeleröffnung, Preisliste, Auftrag von PM,
     Kundenanfrage, Reklamation/Retoure, Bestellung/Liefertermin, Marketing/DayDeal, Lieferant, Info
   - **Stand** des Verlaufs in 1–2 Sätzen
   - **Wer ist dran:** «Du bist dran», «Wartet auf andere» oder erledigt
   - nur die **Aufgaben, die nach dem letzten Stand noch offen sind**
   Jede Mail zeigt auch, ob sie schon **beantwortet** oder **weitergeleitet** wurde – von dir oder vom Team.
   Im Bereich «Verlauf, Details und Antwort» steht der Verlauf mit kurzem Auszug pro Nachricht.
   Filter pro Postfach: «Nur wo ich dran bin» und nach Kategorie.
   Ist eine Mail inzwischen beantwortet, kannst du ihre Aufgaben mit einem Klick als erledigt markieren.
   Antwortet eine Kollegin aus ihrem eigenen Postfach (nicht aus dem Team-Postfach), sieht das Tool das nicht.
5. **Klick auf den Betreff** öffnet die Mail direkt in Outlook.
6. Korrigierst du Kategorie/Priorität oder löschst eine Aufgabe, merkt sich das Tool das als Beispiel.
7. **Antwort-Vorschläge:** In der aufgeklappten Mail «Antworten vorschlagen» drücken (optional vorher einen
   Hinweis eingeben, z.B. «Teillieferung ja, Rest im Januar»). Die KI liest den ganzen Verlauf – frühere Mails,
   deine und die Antworten des Teams – und schlägt 2–3 passende Reaktionen vor, z.B. «Bestätigen», «Rückfrage»
   oder «An PM weiterleiten». Text bei Bedarf anpassen, dann «In Outlook: Antworten», «Allen antworten» oder
   «Weiterleiten» drücken: Outlook öffnet das passende Fenster, dein Text steht oben, Signatur und Verlauf
   darunter. **Gesendet wird erst, wenn du in Outlook selbst auf «Senden» drückst.** «Als Entwurf» legt die
   Antwort still im Ordner «Entwürfe» ab. Deine Änderungen am Text merkt sich das Tool als Schreibstil.
   **Schreiben wie:** Hier wählst du, in wessen Stil die Vorschläge klingen sollen. «Wie ich» nimmt deine
   gesendeten Mails (bevorzugt an dieselbe Person oder zum selben Thema) als Vorbild. «Wie Ben …» nimmt die Mails,
   die dieser PM dir geschrieben hat – praktisch, wenn du in seinem Namen antwortest. Die KI übernimmt Anrede,
   Gruss, Ton und typische Formulierungen, nicht den Inhalt. Die Vorbild-Mails werden nur für diese eine Anfrage
   gelesen und nirgends gespeichert. «Neutral» schreibt ohne Vorbild.
   **Anhänge:** «Anhänge lesen und auswerten» liest PDF, Excel/CSV, Word und PowerPoint der Mail. Pro Anhang
   siehst du eine kurze Zusammenfassung mit den wichtigsten Fakten (Preise, Fristen, Konditionen). Eine
   Preisliste wird erkannt (Anzahl Artikel, Währung) und lässt sich direkt als Excel umwandeln. Unter «Frage zu
   diesem Anhang» stellst du Fragen dazu, z.B. «Bis wann gilt das Angebot?». «Zu Dokumenten fragen hinzufügen»
   legt den Anhang im Wissens-Ordner ab – danach können alle Fragen dazu stellen, auch über die Startseite.
   Die ausgewerteten Anhänge fliessen auch in die Antwort-Vorschläge ein. Ohne diesen Knopf wird nichts
   gespeichert.
8. **Was steht an** zeigt alle offenen Aufgaben in einer Liste, nach Dringlichkeit gruppiert (überfällig / heute /
   morgen / diese Woche / später / ohne Frist). Links filterst du nach PM, Bereich (Mails beantworten, Artikel
   eröffnen, Preise, WEP, MPT, Marketing / DD, Reklamation, Bestellung, Präsentation, Aufträge, Eigene) oder
   Quelle (Mail, MPT, Eigene); die Zahlen zeigen, was mit den übrigen Filtern übrig bleibt. Oben suchst du nach
   Stichwörtern, Absendern oder Lieferanten. Die Filter bleiben gespeichert, «Filter zurücksetzen» zeigt wieder
   alles. Abhaken mit ✓, unter «…» PM oder Bereich ändern (deine Wahl bleibt, auch wenn die Mail neu eingeordnet
   wird). Aufgaben aus Mails stehen als «Mail von … – Stichwörter», darunter was zu tun ist.
   Beim ersten Mal trägst du deine 4 PMs ein; Aufgaben ohne PM stehen unter «Ohne PM» – einmal zuordnen,
   danach kommen Mails desselben Absenders automatisch zum richtigen PM.
   Unten unter **Zuständigkeiten** lädst du deine Liste hoch (Excel/CSV mit Code | PM-Kürzel | HerstellerID |
   Artikel | Hersteller | Shop Bezeichnung | Kategorie). Unbekannte Kürzel ordnest du einmal einem PM zu.
   Danach landen Mails, in deren Absender, Absender-Adresse oder Betreff ein Hersteller oder Shopname aus
   der Liste vorkommt, automatisch beim zuständigen PM (betreuen mehrere PMs einen Hersteller, gewinnt der
   mit den meisten Artikeln). Unter jedem PM-Namen stehen seine wichtigsten Kategorien. Mit «Zuordnung
   testen» prüfst du einen Absender oder Betreff. Die Liste bleibt lokal in `daten/`; eine neue Liste
   hochladen ersetzt die alte. Von Hand zugeordnete Absender haben immer Vorrang.
   Export als JSON oder CSV für die Pendenzen-App.

Gespeichert wird pro Mail nur Mail-ID, Betreff, Absender, Datum, Kategorie, Priorität und die Aufgaben –
nie der Mailtext.

## Wissen (eigene Dokumente fragen)

Auf der Seite **Wissen** fragst du deine eigenen Unterlagen, z.B. «Welche Zahlungsbedingungen hat Lumina?»,
«Was kostet PL-6060-40 netto?» oder «Wie läuft eine Artikeleröffnung ab?». Das Tool sucht die passenden
Stellen, die lokale KI antwortet nur daraus und nennt die Quellen [1], [2] … mit Datei und Seite. Steht es
nicht drin, sagt sie das. **Nur suchen** zeigt sofort die Fundstellen, ohne KI.

1. Dokumente in den **Wissens-Ordner** kopieren (Pfad steht auf der Seite, Standard `daten/wissen/`;
   «Ordner öffnen» öffnet ihn im Explorer) oder auf der Seite hochladen. Unterordner gehen auch.
   Unter «Anderen Ordner wählen» kannst du stattdessen einen eigenen Ordner angeben (z.B. auf OneDrive).
2. **Einlesen** drücken. Neue und geänderte Dateien werden gelesen, gelöschte aus der Suche entfernt.
   Läuft im Hintergrund; ohne Grafikkarte dauert ein grosses PDF mit `bge-m3` etwa eine Minute.

Lesbar sind PDF, Word (.docx), Excel/CSV (jede Zeile mit Spaltennamen, z.B. «Nettopreis CHF: 89.5»),
PowerPoint, Text und HTML – also auch Seiten, die du aus Confluence/Competec als PDF, Word oder HTML
exportierst. Gescannte PDFs ohne Text gehen nicht (zuerst mit Texterkennung speichern).

Die Suche kombiniert **Wortsuche** (gleiche Wörter, Artikelnummern, EAN) und mit `bge-m3` auch die
**Bedeutung** (findet «30 Tage netto» bei der Frage nach dem Zahlungsziel). Ohne `bge-m3` funktioniert
nur die Wortsuche; nach `ollama pull bge-m3` einfach nochmals «Einlesen». Gut geeignet für klare Fakten
aus einzelnen Dokumenten; weniger für Fragen über sehr viele Dokumente (z.B. «welcher Lieferant ist
insgesamt am günstigsten?») – dafür sind Preislisten-Vergleich und eure Systeme besser. Bei Wichtigem
kurz an der Quelle prüfen («Datei öffnen» bei jeder Quelle).

Alles bleibt auf dem Laptop: die Dateien im Wissens-Ordner, Textabschnitte und Suchindex in
`daten/wissen.sqlite` (nicht im Git). Beim Entfernen wird eine Datei nur gelöscht, wenn sie im
Standardordner liegt; in einem eigenen Ordner wird nie etwas gelöscht. Kläre vorher, ob du interne
Seiten lokal ablegen darfst.

## Chat-Assistent (Knopf unten rechts)

Der runde Chatbot-Knopf öffnet auf jeder Seite ein Chatfenster (vergrössern ⤢, leeren, minimieren –).
Beispiele:

- «Welche Aufgaben habe ich heute?», «Welche Aufgaben habe ich von Petra?»
- «Bei welchen Mails wird eine Antwort erwartet?», «Muss ich bei Marco noch antworten?»
- «Welche Mails habe ich übersehen?» – seit mindestens 3 Tagen ungelesen, oder es wird eine Antwort
  erwartet und seit 3 Tagen kam keine
- «Suche Mails zu Lumina», «Hat sich Lumina diese Woche gemeldet?», «Mails von Petra der letzten 2 Wochen»
- «Fasse Nr. 2 zusammen», «Antwort auf Nr. 1 entwerfen» (Nummer aus der letzten Liste; Entwurf nur speichern,
  nie senden)
- «Welche Konditionen hat Lumina laut Vertrag?», «Was kostet PL-6060-40?» – Antwort aus deinen Dokumenten
  auf der Seite «Wissen», mit Quellen

Durchsucht werden alle in Outlook eingebundenen Postfächer (eigenes, Gruppen, freigegebene) mit allen
Ordnern ausser Gelöschte, Junk, Entwürfe, Gesendete, Postausgang. Welche Postfächer: ⚙ im Chatfenster.
Antworten zeigen immer die Mails, aus denen sie stammen. Der Verlauf und die Mailtexte bleiben nur im
Arbeitsspeicher und werden nicht gespeichert.

## Ablauf Artikeleröffnung

1. Datenblätter (PDF) und/oder Preisliste hochladen. Datenblätter werden über Artikelnummer/EAN der
   passenden Preislistenzeile zugeordnet.
2. Jeder Wert zeigt Herkunft und Sicherheit: **sicher** (beschriftet im Datenblatt oder aus der Preisliste),
   **⚠ unsicher** (ohne Beschriftung, mehrere Werte oder von der KI), **✎ manuell** (von dir korrigiert).
   Optional «Fehlende Felder mit KI suchen»: übernommen wird nur, was wörtlich im Datenblatt steht.
3. Titel und Kurzbeschreibung entstehen nach Regeln (änderbar unter «Regeln für Titel und Kurzbeschreibung»).
4. **Zielformat:** Vorlagen-Excel hochladen, die Spalten werden übernommen und zugeordnet; mit «Als Zielformat
   speichern» bleibt es für das nächste Mal. In Spalten mit Einheit («Leistung [W]») kommt nur die Zahl.
5. Excel herunterladen: Blatt «Artikel» (unsichere Werte gelb) und «Quellen» (Textstelle pro Wert).

## Gelerntes

Lieferanten-Profile, Mail-Korrekturen und Antwort-Stil liegen in `daten/gelernt.sqlite` (nur lokal, nicht
im Git). Auf der Seite **Gelerntes** einzeln löschen oder alles zurücksetzen. Unter Einstellungen die
**eigene Firma** eintragen, damit sie nie als Lieferant vorgeschlagen wird.

## Beispieldateien (Fantasiedaten)

`beispiele/` enthält Preislisten (PDF/Excel), Datenblätter, eine Vorlage für die Artikeleröffnung und
Beispielmails zum Ausprobieren. Alle Namen und Zahlen sind erfunden.

## Ablauf Jahresgespräch

1. Beim ersten Mal die Steffen-Präsentation als Muster hochladen und **«Als Standard-Muster speichern»** klicken
   (landet in `vorlagen/Jahresgespraech_Muster.pptx`). Danach nicht mehr nötig.
2. Ausgefüllte Eingabe-Excel hochladen.
3. Optional Bilder hochladen (Logo, Screenshots). Die Dateinamen müssen genau so heissen wie in der Excel.
   Die Tabelle zeigt, welche Bilder erwartet werden und welche fehlen. Fehlende Bilder werden zu Platzhaltern.
4. **«Präsentation erstellen»** → PowerPoint herunterladen.

Das Script `jahresgespraech_generator.py` funktioniert weiterhin auch allein im Terminal.

## Für Entwickler: Website ändern

Die Oberfläche ist eine React-App in `web/frontend` (Vite). Der Python-Server `web/server.py` (FastAPI) liefert
die fertig gebaute Oberfläche aus `web/dist` aus und stellt unter `/api` alle Funktionen bereit – die Logik
sind die bestehenden Module (pendenzen, mail_quelle, ki, kern, …). Auf dem Arbeitslaptop braucht es dafür
**kein Node.js**: `web/dist` ist im Repository. Nach Änderungen an der Oberfläche (nur auf einem Rechner mit
Node.js): `cd web/frontend`, `npm install`, `npm run build`.
