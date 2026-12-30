# Arbeits-Assistent – Anleitung

Der Arbeits-Assistent ist eine Website, die nur auf deinem Laptop läuft (http://localhost:8502). Er ordnet deine
Mails, sammelt deine Aufgaben und nimmt dir Arbeit mit Preislisten, Artikeln und Präsentationen ab. Alle Daten
bleiben auf dem Laptop, und gesendet wird nie etwas von selbst.

Auf jeder Seite erklärt oben rechts **«So geht's»** in drei Schritten, was zu tun ist. Bei Preislisten, Tabellen und
Artikeln gibt es dazu **«Mit Beispiel ausprobieren»** mit erfundenen Daten.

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

   Die Modelle sind ca. 1.9 GB, 4.7 GB und 1.2 GB gross. `bge-m3` ist freiwillig und nur für «Dokumente fragen»
   (Suche nach Bedeutung statt nur nach gleichen Wörtern).

## Starten

Doppelklick auf **start.bat** oder auf das Desktop-Symbol. Der Browser öffnet sich von selbst. Zum Beenden das
schwarze Fenster schliessen. Läuft das Tool schon, öffnet ein zweiter Klick nur den Browser. Nach einem Update
installiert start.bat fehlende Pakete selbst, das dauert einmal kurz.

**Symbol auf dem Desktop:** einmal **Desktop-Symbol-anlegen.bat** doppelklicken. Per Rechtsklick → «An Taskleiste
anheften» geht es auch in die Taskleiste. Wurde der Ordner verschoben, das Skript nochmals ausführen.

**Beim Anmelden automatisch starten:** Windows-Taste + R, `shell:startup` eingeben, Enter, und die
Desktop-Verknüpfung in den geöffneten Ordner kopieren.

Das alte Tool (Streamlit) startet weiterhin mit **start-alt.bat** (http://localhost:8501). Beide nutzen dieselben Daten.

## Die Oberfläche

Links ist das Menü. Die Namen im Menü sind überall dieselben wie die Titel der Seiten. Die rote Zahl bei «Was steht an»
zeigt, wie viele Aufgaben heute dringend sind. Der farbige Tropfen zeigt, wo du gerade bist.

**Suchen** (oben im Menü oder Strg + K) findet Seiten, Aufgaben und Dokumente. Getippten Text kannst du dort auch gleich
als Aufgabe notieren oder dem Assistenten geben.

**Assistent** (daneben) öffnet rechts ein Gespräch. Es bleibt offen, wenn du die Seite wechselst, und verdeckt auf
grossen Bildschirmen nichts. Auf der Startseite springt der Knopf ins grosse Eingabefeld.

**Dein Profil** (dein Name unten links) öffnet alles Persönliche. «Aussehen anpassen» zeigt jede Änderung sofort: deine
Farbe, hell, dunkel oder wie Windows, Schriftgrösse und Schriftart, Hintergrund (fliessendes Wasser, ruhig, einfarbig oder ein
eigenes Foto), Durchsichtigkeit, Ecken, Abstände, Bewegung und starker Kontrast. Text bleibt bei jeder Farbe gut lesbar. Der
Schalter neben deinem Namen wechselt direkt zwischen hell und dunkel.

**Mehrere Personen am selben Laptop:** Unter deinem Namen «Weitere Person» wählen. Jede Person hat ihr eigenes Aussehen, Menü,
ihre eigene Startseite und eigene Vorgaben für PowerPoint und PDF. Ein Profil ist aber keine Anmeldung: Aufgaben, Mails und
Preislisten sehen alle, die den Laptop benutzen.

**Wasser und Leistung:** Das Wasser im Hintergrund zeichnet die Grafikkarte. Nach einer Minute Pause steht es still, ohne
Grafikkarte bewegt es sich gar nicht. Wer es ruhiger mag, stellt unter Aussehen die Bewegung auf «Wenig» oder «Keine».

**Rückgängig:** Wenn du etwas abhakst, löschst oder ausblendest, erscheint unten kurz eine Meldung mit «Rückgängig».
Gelöschte Aufgaben werden erst nach einer Stunde endgültig entfernt.

**Im schmalen Fenster** (z.B. neben Outlook) zeigt das Menü nur Symbole, mit grosser Schrift schon etwas früher. Der Knopf mit
den drei Strichen klappt es auf. Auf grossen Bildschirmen verkleinerst du das Menü mit dem Knopf oben rechts im Menü.

## Start

Die Kugel zeigt deinen Tag: Mit jeder erledigten Aufgabe steigt das Wasser, und ist alles erledigt, leuchtet sie. Der Ring hat
für jede heute fällige Aufgabe ein Stück. Daneben schreibst du dem Assistenten, was du willst:

- «Was ist heute dringend?» oder «Was ist für Ben offen?»
- «Notiere: Muster an Meier senden bis Freitag für Ben» – Frist und PM werden aus dem Satz erkannt.
- «Merk dir, Lumina gibt 2 % Skonto» – siehe Gedächtnis.
- «Erstelle eine PowerPoint», «Preisliste umwandeln», «Preislisten vergleichen», «Artikel eröffnen» – der Assistent
  fragt nach den Dateien und gibt dir das Ergebnis zum Herunterladen. Bei PowerPoint öffnet «Folien ansehen» die Folien zum
  Ändern.
- «Termine heute», «Meetings diese Woche», «Was hat Ben morgen im Kalender?» (wenn Ben seinen Kalender in Outlook für dich
  freigegeben hat).
- Fragen zu Mails und zu deinen Dokumenten.

Darunter steht, was heute dran ist, bei welchen weiteren Mails du etwas tun musst, was in den nächsten fünf Arbeitstagen
fällig wird und wer dir seit mehr als zwei Tagen eine Antwort schuldet. Ein Klick auf eine Zeile öffnet ein Fenster mit
allem dazu, ein Klick auf den Kreis hakt sie ab. Ist auf dem Laptop eine deutsche Windows-Stimme installiert, liest dir
**Vorlesen** den Überblick vor. Dafür wird nie eine Online-Stimme benutzt.

Welche Bereiche hier stehen, in welcher Reihenfolge und welche eigenen Schnellfragen als Knopf erscheinen, stellst du unter
Einstellungen › Menü, Start ein. Dort wählst du auch, ob nach dem Öffnen eine andere Seite zuerst kommt.

## Mails

Beim ersten Mal **Mails holen**, danach genügt oben **Aktualisieren**. Die Mails sind nach wenigen Sekunden da, zuerst mit
festen Regeln eingeordnet. Die KI schaut sie danach im Hintergrund genauer an, und du kannst schon arbeiten. Was du in der
Zwischenzeit abhakst, löschst oder änderst, bleibt so.

**Du bist dran / Andere sind dran / Alle:** Das Tool liest den ganzen Verlauf (frühere Mails, deine Antworten und die des
Teams) und zeigt, wer am Zug ist, ob schon jemand geantwortet hat und welche Aufgaben noch offen sind. Antwortet eine
Kollegin aus ihrem eigenen Postfach statt aus dem Team-Postfach, sieht das Tool das nicht.

**Antwort vorschlagen:** Die KI schreibt zwei bis drei Vorschläge. Vorher kannst du angeben, was drinstehen soll und in
wessen Stil («Wie ich» nimmt deine gesendeten Mails als Vorbild, «Wie Ben …» die Mails, die Ben dir geschrieben hat).
«In Outlook öffnen» legt den Text ins passende Fenster. **Gesendet wird erst, wenn du in Outlook selbst auf «Senden»
drückst.** Bei Mails, die auf andere warten, heisst der Knopf «Nachfassen».

**Mehr** zeigt pro Mail den Verlauf, die Anhänge und die Einordnung. Anhänge werden zusammengefasst, du kannst Fragen dazu
stellen und sie in «Dokumente fragen» aufnehmen. Eine Preisliste öffnest du direkt für das ImportTool oder die
Artikeleröffnung, auf Wunsch zusammen mit den Datenblättern aus derselben Mail. Änderst du Thema oder Wichtigkeit, merkt sich
das Tool das für ähnliche Mails. Der Papierkorb bei einer Aufgabe heisst «das ist keine Aufgabe»
und wird ebenfalls gelernt.

**Postfach und Zeitraum** (unten): Zeitraum, Anzahl, Unterordner und das Team-Postfach. Fehlt eures in der Liste,
«Anderes Postfach» wählen und die Adresse eingeben (braucht Leserechte). Mails gehen auch als Datei (.eml, .msg, .txt).

**Automatisch prüfen** (unten): Solange das Tool läuft, schaut der Assistent selbst in dein Postfach, normalerweise alle
3 Stunden zwischen 7 und 17 Uhr von Montag bis Freitag. Er ordnet neue Mails ein, liest die Anhänge, legt Aufgaben an und
meldet Dringendes mit einer Windows-Meldung.

Geholte Mails bleiben da, wenn du das Tool schliesst und wieder öffnest («Stand heute 09:41»).

## Was steht an

Alle offenen Aufgaben aus Mails, MPT und eigenen Notizen in einer Liste, das Dringendste zuoberst. Aufgaben aus Mails
heissen «Mail von … – Stichwörter», MPT-Einträge «Name – Budget» mit Status, Start, Ende und Fälligkeit.

- **Abhaken:** Klick auf den Kreis. Unter «Erledigt» findest du alles wieder und kannst es wieder öffnen.
- **Ändern:** Klick auf die Zeile oder den Stift. Text, Frist, PM und Bereich lassen sich ändern. Deine Fassung bleibt,
  auch wenn die KI die Mail später nochmals einordnet.
- **Filtern:** oben nach Zeit (überfällig, heute, nächste 7 Tage), links nach PM, Bereich und Quelle, dazu die Suche.
  Was gerade gefiltert ist, steht über der Liste und lässt sich einzeln entfernen.
- **Neue Aufgabe:** einfach losschreiben, z.B. «Muster an Meier senden bis Freitag für Ben».
- **PM zuordnen:** Aufgaben ohne PM haben ein Auswahlfeld. Einmal zuordnen, danach kommen Mails desselben Absenders
  automatisch zum richtigen PM.
- **Screenshots:** Bild-Symbol anklicken und mit Strg + V einfügen (Win + Shift + S macht einen Ausschnitt). Die Bilder
  liegen nur auf dem Laptop und werden mit der Aufgabe gelöscht.
- **Drucken, exportieren** (ganz unten): als PDF (auch nur für einen PM), Liste drucken, als Excel oder für die
  Pendenzen-App.

### MPT einlesen

Oben rechts auf **MPT einlesen**. Am genauesten ist es, im MPT die Zeilen zu markieren und mit Strg + C und Strg + V zu
kopieren. Ein Screenshot geht auch, am besten mit der Kopfzeile. In der Vorschau kannst du Fälligkeit und PM korrigieren
und Einträge abwählen.

Aus jedem Eintrag wird eine Aufgabe mit einer **Erinnerung 3 Arbeitstage vor der Frist** (ohne Wochenenden und Feiertage im
Aargau). Liest du dieselbe Liste später nochmals ein, werden die Aufgaben aktualisiert statt verdoppelt. «Frei» und
«Gebucht» heissen: noch auszufüllen. «In Produktion» heisst: Das Marketing hat schon übernommen, dafür gibt es keine
Aufgabe, und eine offene wird abgehakt.

Gelesen wird mit der in Windows eingebauten Texterkennung. Der Screenshot wird nicht gespeichert.

## Preisliste umwandeln

PDF, Excel oder CSV auf die Fläche ziehen. Mehrseitige PDFs liest das Tool ganz: Wiederholte Überschriften, Überträge und
Fusszeilen fallen weg, Artikel über einen Seitenwechsel bleiben zusammen, und breite Tabellen, die auf mehrere Blätter
nebeneinander gedruckt wurden, setzt es wieder zusammen. Ganz unten siehst du, wie viele Artikel auf welcher Seite stehen.

Danach wählst du, was du brauchst:

- **Preise einlesen:** die CSV für das ImportTool.
- **Neue Artikel eröffnen:** weiter zur Excel für das Artikelerfassungsjournal in Navision (nächstes Kapitel).
- **Liste weiterverwenden:** eine saubere Liste mit allen Angaben, als Excel zum Rechnen oder als PDF zum Weiterleiten.

Was du am häufigsten brauchst, steht zuvorderst. Das stellst du unter Einstellungen › Menü, Start ein.

Darunter stehen die erkannten Spalten («Ändern», falls etwas nicht stimmt) und die Artikel. Den Reiter «Zu prüfen» kurz
anschauen: Dort fehlt etwas, eine EAN ist ungültig oder eine Artikelnummer kommt doppelt vor. Trägst du den Lieferanten ein,
merkt sich das Tool deine Spalten für das nächste Mal.

**Die CSV für das ImportTool** hat in der ersten Zeile die Überschriften Herstellerartikelnummer, Lieferantenartikelnummer,
EAN, Einkaufspreis, Listenpreis, Lagerbestand und Staffelmenge, soweit sie in der Liste vorkommen. Getrennt wird mit
Semikolon, Preise haben einen Punkt und keine Tausendertrennzeichen. Artikel ohne Nummer oder ohne Einkaufspreis kommen nicht
hinein, das Tool sagt dir, welche das sind. Hat die Liste nur eine Artikelnummer, wählst du, ob sie vom Hersteller oder vom
Lieferanten ist. Die CSV bitte nicht zuerst in Excel öffnen und speichern, sonst gehen führende Nullen und EAN verloren.

In Navision die Kreditoren- oder Artikelkarte öffnen, Shift + Ctrl + I drücken, den Lieferanten wählen, «Preisliste
hochladen» und die Spalten zuordnen. Danach unter Kreditoren & Einkauf › Preiskalkulation prüfen und mit «Speichern»
übernehmen.

Gut zu wissen: Steht kein Einkaufspreis in der Liste, wird er pro Stück berechnet (Nettobetrag ÷ Menge, sonst Bruttopreis
÷ Preiseinheit × (1 − Rabatt)). Übertrag, Total und Zwischentitel landen unter «Ausgelassen». Findet das Tool in einem PDF
keine Tabelle, kann die KI die Artikel aus dem Text lesen. Eingescannte Seiten liest die Texterkennung von Windows. Prüfe
diese Zeilen genauer oder frag den Lieferanten nach dem Original.

## Preislisten vergleichen

Alte und neue Liste wählen, auch gemischt aus PDF, Excel und CSV. Abgeglichen wird über Artikelnummer, sonst
Herstellernummer, EAN oder E-Nr. Die Reiter zeigen geänderte Preise, neue und weggefallene Artikel, andere Angaben und «Zu
ändern»: genau das, was im System angepasst werden muss. Alles steht auch in der Excel, und «Als PDF» macht daraus einen
Bericht zum Weiterleiten. Die neuen Artikel kannst du von dort mit einem Klick eröffnen.

## Tabelle → Excel

Steht in einer Mail eine Tabelle: ganze Tabelle mit Überschriften markieren, Strg + C, und auf dieser Seite Strg + V. Das
geht auch im Assistenten und im Eingabefeld auf der Startseite, und genauso mit Zellen aus Excel oder einer Webseite. Das
Tool weist auf leere Zellen, doppelte Zeilen und Ausreisser hin. Preise und Mengen werden zu Zahlen, Artikelnummern und EAN
bleiben genau so stehen. Herunterladen kannst du die Tabelle als Excel oder als PDF.

## Artikel eröffnen

Preisliste wählen und, wenn du hast, die Datenblätter dazu. Daraus wird die Excel für das Artikelerfassungsjournal in
Navision. Vorlage-Artikel und Kreditorennr. trägst du oben einmal ein, sie gelten für alle Zeilen, und das Tool merkt sie sich
pro Lieferant. In der Tabelle lässt sich jedes Feld ändern, Lücken sind gelb. Wähle nur die Artikel an, die du brauchst.

Das Tool hält sich an diese Regeln:

- Spalte A ist immer der Vorlage-Artikel. Nummer und Nummer 2 bleiben leer, die vergibt Navision.
- EAN nur mit 13 gültigen Stellen, sonst bleibt das Feld leer. Kommt eine EAN mehrmals vor, siehst du einen Hinweis.
- Einheit ist nur Stk oder Pack. Die Menge pro Verkaufseinheit steht nur bei Pack.
- Preise haben einen Punkt und keine Tausendertrennzeichen.

Ob ein Vorlage-Artikel gesperrt ist oder «Kein Verkauf = Ja» hat, sieht das Tool nicht. Bitte in Navision nachsehen.

**Einmal einrichten:** Unter «Spaltennamen wie in Navision» die leere Vorlage hineinziehen, die du im Erfassungsjournal
herunterlädst (Artikel & Lager › Artikel erfassen/anlegen › Excel-Import). Das Tool füllt danach genau diese Datei aus, so
stimmen die Überschriften sicher. Ohne Vorlage nimmt es «Einkaufspreis» und «Vorgänger». Heisst es bei euch anders, änderst du
die Namen dort von Hand.

**In Navision:** Excel importieren, auf das grüne Häkchen in Spalte 2 achten und mit F11 anlegen.

Der Reiter «Titel, Beschreibung, Technik» macht aus den Datenblättern die Texte und technischen Daten für den Webshop. Zu
jedem Wert steht, wo er gefunden wurde, unsichere sind gelb. «Fehlende Angaben mit der KI suchen» übernimmt nur, was wörtlich
im Datenblatt steht. Unter «Euer Excel-Format» hinterlegst du eure Vorlage, unter «Aufbau von Titel und Kurzbeschreibung» die
Regeln für die Texte.

## Präsentation erstellen

Zahlen hineingeben, die fertigen Folien anschauen, ändern, herunterladen. Du siehst immer die echten Folien und nicht nur eine
Skizze.

- **Aus Excel oder CSV:** Datei hineinziehen oder eine kopierte Tabelle mit Strg + V einfügen. Das Tool erkennt Tabellen,
  Totale, Jahre und Einheiten, wählt passende Diagramme und schreibt den Satz darunter aus deinen Zahlen.
- **Aus Stichworten:** eine Leerzeile beginnt eine neue Folie, die erste Zeile ist ihr Titel.
- **Jahresgespräch:** Zahlen direkt im Formular eintragen (Zeilen aus Excel kannst du einfügen) oder die ausgefüllte
  Eingabe-Excel hineinziehen. Daneben entstehen die 17 Folien im Firmen-Design. Beim ersten Mal hinterlegst du dafür einmal eine
  fertige Jahresgespräch-Präsentation als Muster. Was angefangen ist, wird laufend gespeichert. Hast du zu einem Thema keine
  Zahlen, fällt die Folie weg und du bekommst einen Hinweis.

**Folie ändern:** Klick auf die Folie. Titel, Satz, Diagrammart, Spalten, Reihenfolge der Balken und Anzahl Einträge lassen sich
umstellen. Folien ordnest du durch Ziehen, das Auge lässt eine weg, und «Folie hinzufügen» bringt Text, Bild, Zwischentitel oder
ein weiteres Diagramm.

**Kontrolle:** Nach jedem Erstellen vergleicht das Tool jede Zahl auf den Folien mit deiner Datei («52 Zahlen mit deiner Datei
verglichen»). In den Notizen jeder Folie steht, woher die Zahlen kommen. Diagramme und Tabellen sind echte PowerPoint-Elemente
und lassen sich dort weiter bearbeiten.

**Design:** ohne Vorlage in deiner Farbe, oder mit eurer eigenen Vorlage (.pptx oder .potx). Vorlage, Schrift, Fusszeile,
Seitenzahlen und die Art der Zahlen merkt sich das Tool pro Person (Einstellungen › PowerPoint, PDF).

Herunterladen kannst du PowerPoint, PDF und «Bericht A4»: derselbe Inhalt als Dokument zum Lesen. Ist PowerPoint installiert,
macht PowerPoint das PDF. Sonst zeichnet das Tool es selbst.

## PDF erstellen

Aus mehreren Bausteinen wird ein sauberes PDF: Excel- und CSV-Tabellen, Bilder, Text, Word, PowerPoint und fertige PDFs. Dateien
hineinziehen, Text schreiben oder Kopiertes einfügen und die Reihenfolge durch Ziehen ändern. Rechts siehst du die Seiten.

- Von einem PDF nimmst du auf Wunsch nur einzelne Seiten, z.B. «1-3, 5».
- Tabellen setzt das Tool sauber: Die Überschriften wiederholen sich auf jeder Seite, breite Tabellen kommen aufs Querformat oder
  werden aufgeteilt, abgeschnitten wird nichts. «Genau wie in Excel» übernimmt stattdessen das Aussehen aus Excel (braucht Excel
  auf dem Laptop). Mit «Diagramm dazu» kommt ein passendes Diagramm davor.
- Seitenzahlen und Fusszeile gelten für das ganze Dokument, auch über eingefügte PDFs.

Auch hier zählt das Tool nach, ob jede Angabe aus deinen Tabellen im PDF steht, und zeigt es an.

Einen Knopf «PDF» gibt es ausserdem bei Preislisten, beim Vergleich, bei kopierten Tabellen, bei «Was steht an», bei Antworten aus
deinen Dokumenten und bei langen Antworten des Assistenten. Ob das PDF sofort gespeichert oder zuerst gezeigt wird, stellst du
unter Einstellungen › PowerPoint, PDF ein.

## Dokumente fragen

Datenblätter, Konditionen oder Abläufe hinzufügen (PDF, Word, Excel, CSV, PowerPoint, Text, HTML) und dann ganz normal
fragen, z.B. «Welche Zahlungsbedingungen hat Lumina?». Die Antwort kommt nur aus deinen Dokumenten und nennt die Quelle.
Steht es nicht drin, sagt der Assistent das. «Nur suchen» zeigt sofort die Fundstellen, ohne KI.

Unter «Ordner und bessere Suche» kannst du einen eigenen Ordner angeben (z.B. auf OneDrive) und nach neuen Dateien suchen
lassen. In einem eigenen Ordner löscht das Tool nie etwas. Mit `ollama pull bge-m3` versteht die Suche auch andere
Formulierungen. Kläre vorher, ob du interne Seiten lokal ablegen darfst, und prüfe Wichtiges kurz an der Quelle.

## Trend-Radar

Beim ersten Mal einschalten. Danach liest das Tool einmal am Tag öffentliche Fachseiten und die Liste neu zertifizierter
Smart-Home-Geräte (Matter). Unter «Für deine PMs» stehen nur Neuheiten zu Themen, die ein PM laut deiner Zuständigkeitsliste
betreut. Auf jeder Karte steht, warum sie dort ist. Meldungen zu Themen, die niemand betreut, liegen unter «Andere Themen».

Stimmt ein PM nicht, änderst du ihn auf der Karte und kannst das gleich für das ganze Thema übernehmen. Rechts siehst du, wer
welches Thema bekommt. «Vormerken» legt beim PM die Aufgabe «Trend prüfen» an, «Ausblenden» nimmt eine Meldung weg.

Weitere Seiten mit RSS-Feed und Wörter, die du nie sehen willst, ergänzt du unter «Quellen und Einstellungen». Es wird nur
gelesen, nichts gesendet. Meldet eine Quelle «Keine Internetverbindung», blockiert vermutlich das Firmen-Netz den Zugriff,
dann die IT fragen.

## Assistent im Gespräch

Beispiele: «Welche Aufgaben habe ich heute?», «Muss ich bei Marco noch antworten?», «Welche Mails habe ich übersehen?»
(seit mindestens 3 Tagen ungelesen oder unbeantwortet), «Suche Mails zu Lumina», «Fasse Nr. 2 zusammen», «Antwort auf Nr. 1
entwerfen», «Was kostet PL-6060-40?». Durchsucht werden alle in Outlook eingebundenen Postfächer, welche genau, stellst du
mit dem Posteingang-Symbol oben im Gespräch ein. Eine kopierte Tabelle fügst du mit Strg + V ein.

## Gedächtnis

Sag dem Assistenten, was er sich merken soll:

- «Merk dir, Lumina gibt 2 % Skonto»
- «Was weisst du über Lumina?»
- «Vergiss das mit Lumina»

Er braucht es, wenn du danach fragst und wenn er Antworten auf Mails vorschlägt. Dort beachtet er, was zum Absender oder
Thema passt, und immer alles mit dem Häkchen «bei jedem Antwort-Vorschlag beachten». Steht ein Termin oder ein Auftrag im
Satz, wird daraus eine Aufgabe («Merk dir: morgen Muster an Meier senden»).

Von selbst merkt er sich nur, was du in «Artikel eröffnen» und «Preisliste umwandeln» einträgst: Kreditorennr.,
Vorlage-Artikel, Herstellercode und Marke pro Lieferant. Ansehen, ändern und löschen kannst du alles unter Einstellungen ›
Gedächtnis. Es bleibt auf diesem Laptop. Passwörter gehören nicht hinein.

## Einstellungen

Diese vier gelten nur für dich und werden sofort gespeichert:

- **Aussehen:** alles, was auch unter deinem Namen im Menü steht.
- **Menü, Start:** Werkzeuge in deine Reihenfolge ziehen oder ausblenden (sie stehen dann unter «Weitere»), Menü mit Namen oder nur
  mit Symbolen, Bereiche der Startseite, erste Seite nach dem Öffnen und eigene Schnellfragen.
- **PowerPoint, PDF:** Vorlage, Schrift, Farbe, Logo, Fusszeile, Seitenzahlen und Schriftgrösse für alles, was das Tool erstellt.
- **Über mich:** dein Name, deine Aufgabe und eure Firma (wird nie als Lieferant vorgeschlagen). Hier entfernst du auch andere
  Personen.

Diese gelten für alle auf dem Laptop, ausser wo «nur für dich» steht:

- **PMs:** für wen ihr arbeitet, mit Kürzeln und Mailnamen. «Welche davon sind deine?» gilt nur für dich: Startseite und Zahlen im
  Menü zeigen dann nur diese PMs. Dazu die Zuständigkeitsliste (Excel, CSV oder PDF mit Code, PM-Kürzel, HerstellerID, Artikel,
  Hersteller, Shop Bezeichnung, Kategorie), damit Mails eines Herstellers und Neuheiten im Trend-Radar zum richtigen PM kommen.
  Unbekannte Kürzel ordnest du einmal zu. Von Hand zugeordnete Absender haben immer Vorrang.
- **Assistent:** wie ausführlich er antwortet und mit welcher Grussformel seine Antwort-Vorschläge enden (nur für dich). Dazu die KI:
  Für Einfaches nimmt das Tool das schnelle Modell (qwen2.5:3b), für Anspruchsvolles das gründliche (qwen2.5:7b). Bei wenig
  Arbeitsspeicher weicht es auf das schnelle aus, und ohne Ollama geht alles mit festen Regeln weiter. Hier stellst du Modell,
  Rechenkerne und das Freigeben des Speichers ein.
- **Gedächtnis:** deine Notizen, die Angaben zu Lieferanten und was sich das Tool aus deinen Korrekturen gemerkt hat.

## Was wird gespeichert?

Alles liegt im Ordner `daten/` auf diesem Laptop und nie im Git. Pro Mail nur Mail-ID, Betreff, Absender, Datum, Einordnung,
Stichwörter und Aufgaben, **nie der Mailtext**. Anhänge und Zusammenfassungen bleiben im Arbeitsspeicher, ausser du nimmst sie
in «Dokumente fragen» auf. Das Gedächtnis und die leere Navision-Vorlage liegen ebenfalls in `daten/`, Dokumente in
`daten/wissen/` oder in deinem eigenen Ordner, Screenshots in `daten/bilder/`, Vorlagen in `vorlagen/`. Profile mit Logo und
Hintergrundbild sowie angefangene Jahresgespräche liegen auch in `daten/`. Dateien, aus denen du PowerPoint oder PDF machst,
bleiben nur im Arbeitsspeicher und sind nach dem Schliessen des Tools weg.

## Wenn etwas nicht geht

- **«Das Tool läuft gerade nicht»** oben auf der Seite: start.bat nochmals starten. Die Seite verbindet sich von selbst.
- **«KI ist aus»** unten im Menü: Ollama starten. Alles andere geht trotzdem.
- **«Wenig Speicher frei»:** grosse Programme schliessen oder unter Einstellungen › Assistent den Speicher freigeben.
- **Die Oberfläche ruckelt:** unter deinem Namen «Aussehen anpassen», Bewegung auf «Wenig» oder den Hintergrund auf «Ruhig».
- **Datei geht nicht:** Die Meldung nennt den Grund, zum Beispiel ein Passwort, und welche Dateitypen möglich sind.
- **Ein PDF wird falsch gelesen:** Im Reiter «Original» siehst du, was das Tool gelesen hat, und unter «Ändern» wählst du die
  Spalten selbst. Hilft das nicht, frag den Lieferanten nach der Excel-Liste.

## Für Entwickler

Die Oberfläche ist eine React-App in `web/frontend` (Vite). Der Python-Server `web/server.py` (FastAPI) liefert die fertig
gebaute Oberfläche aus `web/dist` und unter `/api` alle Funktionen; die Logik sind die Module im Hauptordner (pendenzen,
mail_quelle, ki, kern, …). Auf dem Arbeitslaptop braucht es **kein Node.js**, weil `web/dist` im Repository liegt. Nach
Änderungen an der Oberfläche (auf einem Rechner mit Node.js): `cd web/frontend`, `npm install`, `npm run build`.

**PowerPoint und PDF:** `excel_lesen.py` erkennt Tabellen, `folien_plan.py` schlägt die Folien vor, `folien.py` baut sie mit
python-pptx und prüft jede Zahl. `folien_bild.py` zeichnet die Vorschau und das PDF, `dokument.py` und `berichte.py` setzen
Dokumente, `pdf_bauen.py` fügt Bausteine zusammen, `office.py` nutzt installiertes PowerPoint, Excel oder Word. Schriften misst
`schrift.py`, darum passt der Text ins Feld, bevor PowerPoint ihn sieht. PDFs öffnet nur `pdfium.py`, weil PDFium keine
gleichzeitigen Zugriffe verträgt. Profile stehen in `profil.py`, die Farben der Oberfläche rechnet
`web/frontend/src/farben.js` aus der gewählten Farbe aus.

Alle Excel-Dateien bekommen ihr Aussehen aus `excel_stil.py`. Tabellen aus PDFs liest `pdf_tabelle.py`. Die Zielspalten der
Preislisten stehen in `kern.py` bei `ZIELSPALTEN`, die Spalten für das ImportTool in `importtool.py`, die für Navision in
`navision.py` bei `FELDER`. Themen und Suchwörter des Trend-Radars stehen in `trend_regeln.py`, das Gedächtnis in
`gedaechtnis.py`. `jahresgespraech_generator.py` läuft auch allein im Terminal. In `beispiele/` liegen erfundene Beispieldateien.
