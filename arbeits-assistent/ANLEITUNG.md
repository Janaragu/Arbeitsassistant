# Arbeits-Assistent – Anleitung

Der Arbeits-Assistent ist eine Website, die nur auf deinem Laptop läuft (http://localhost:8502). Er ordnet deine
Mails, sammelt deine Aufgaben und nimmt dir Arbeit mit Preislisten, Artikeln und Präsentationen ab. Alle Daten
bleiben auf dem Laptop, und gesendet wird nie etwas von selbst.

Fast alles geht über den **Chat** auf der Startseite: Du schreibst, was du brauchst, oder ziehst eine Datei hinein, und das
Ergebnis steht rechts daneben. Wer lieber klickt, findet alle Tools hinter den neun Punkten oben links. Dort erklärt
**«So geht's»** jede Seite in drei Schritten, und bei Preislisten, Tabellen und Artikeln gibt es **«Mit Beispiel
ausprobieren»** mit erfundenen Daten.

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

**Oben in der Mitte** sind drei Wege: Chat, Was steht an und Trends. Die rote Zahl zeigt, was heute dringend ist, die andere,
wie viele Neuheiten du noch nicht gesehen hast.

**Die neun Punkte oben links** öffnen das Kästchen mit den Tools: Mails, Preisliste umwandeln, Preislisten vergleichen, Tabelle
in Excel, Artikel eröffnen, Präsentation, PDF erstellen, Dokumente fragen und Einstellungen. Solange es offen ist, genügt auch
ein Buchstabe, zum Beispiel P für Preisliste oder M für Mails.

**Rechts oben** siehst du, wie es der KI geht. Ein Klick zeigt den Grund und den passenden Knopf. Daneben ist dein Zeichen mit
allem Persönlichen: Aussehen, hell oder dunkel, Kästchen und Startseite einrichten, weitere Person.

**Suchen** (Strg + K) findet Seiten, Aufgaben, Dokumente und Designs. Getippten Text kannst du dort auch gleich als Aufgabe
notieren oder dem Chat geben.

**Rückgängig:** Wenn du etwas abhakst, löschst oder ausblendest, erscheint unten kurz eine Meldung mit «Rückgängig».
Gelöschte Aufgaben werden erst nach einer Stunde endgültig entfernt.

**Im schmalen Fenster** (z.B. neben Outlook) rückt alles untereinander. Einzelheiten öffnen sich dann in einem Fenster statt
rechts daneben.

**Mehrere Personen am selben Laptop:** Klick auf dein Zeichen und «Weitere Person». Jede Person hat ihr eigenes Aussehen, ihr
Kästchen, ihre Startseite und eigene Vorgaben für PowerPoint und PDF. Ein Profil ist aber keine Anmeldung: Aufgaben, Mails und
Preislisten sehen alle, die den Laptop benutzen.

## Chat

Ein Feld für alles. Dateien ziehst du irgendwo ins Fenster, Tabellen und Screenshots fügst du mit Strg + V ein. Der Chat sagt
dir, was er erkannt hat («Das ist eine Preisliste mit 60 Artikeln»), und schlägt vor, was er damit machen kann. Du klickst oder
schreibst einfach:

- **Mit Dateien:** «Mach daraus ein Excel», «CSV fürs ImportTool», «Was ist teurer geworden?» (mit zwei Listen), «Eröffne die
  neuen Artikel», «Mach Folien daraus», «Füg alles zu einem PDF zusammen», «Fass das zusammen», «Welche Zahlungsfrist steht
  darin?»
- **Mit einem Screenshot:** Ist eine Tabelle darauf, bekommst du gleich die Excel. Aus einer MPT-Liste werden auf Wunsch Aufgaben.
- **Weiter mit dem letzten Schritt:** «Nochmal», «Alles in eine Tabelle» und «Das stimmt nicht» beziehen sich auf das, was der Chat
  gerade gemacht hat. Gibst du neue Bilder mit «Jetzt sollte es besser sein», macht er damit dasselbe wie vorhin.
- **Aus Mails:** «Mach aus der Preisliste von Anna ein Excel», «Antworte Lumina, dass die Teillieferung passt», «Welche Mails
  warten auf mich?», «Welche Mails habe ich übersehen?», «Suche Mails zu Lumina».
- **Aufgaben und Termine:** «Was ist heute dringend?», «Notiere: Muster an Meier senden bis Freitag für Ben», «Erinnere mich am
  Montag an die Preisliste», «Termine morgen», «Was hat Ben morgen im Kalender?» (wenn Ben seinen Kalender in Outlook für dich
  freigegeben hat).
- **Nachschlagen:** «Wer ist für Lumina zuständig?», «Was kostet LU-6060-40?», «Welche Zahlungsbedingungen hat Lumina?»
- **Schreiben:** «Schreib einen kurzen Text zur LED-Lichterkette», «Übersetze das auf Französisch».
- **Merken:** «Merk dir, Lumina gibt 2 % Skonto», «Was weisst du über Lumina?», «Vergiss das mit Lumina».
- **Aussehen:** «Mach es dunkel», «Schrift grösser», «Design Papier».

Rechts steht das Ergebnis: Tabelle, Folien, PDF-Seiten, Antwort-Entwurf oder die Stellen im Dokument. Darunter sind die Knöpfe
zum Herunterladen, und «Genauer ansehen» öffnet dasselbe im Tool, wenn du etwas ändern willst. Du kannst im selben Gespräch
weiterfragen, frühere Ergebnisse wieder anklicken und eine Arbeit mit dem Quadrat im Feld abbrechen. Fehlt eine Angabe, fragt
der Chat danach.

**Ohne KI geht das meiste auch.** Preislisten, Vergleiche, Folien, PDFs, Aufgaben und Zuständigkeiten rechnet das Tool mit
festen Regeln, und Fragen zu Tabellen beantwortet es direkt aus der Tabelle. Dann steht «ohne KI, direkt aus der Tabelle»
darunter. Die KI braucht es für Texte, Zusammenfassungen und Fragen zu längeren Dokumenten.

Solange kein Gespräch läuft, zeigt die Startseite deinen Tag und darunter die Karten «Was steht an» und «Trends». Ein Klick auf
eine Zeile öffnet sie, ein Klick auf den Kreis hakt sie ab. Welche Karten hier stehen (auch die nächsten Tage, weitere Mails und
«Wartet auf Antwort»), eigene Beispielsätze und die erste Seite nach dem Öffnen stellst du unter Einstellungen › Kästchen, Start
ein. Ist auf dem Laptop eine deutsche Windows-Stimme installiert, liest dir **Vorlesen** den Überblick vor. Dafür wird nie eine
Online-Stimme benutzt.

## Aussehen

Klick auf dein Zeichen oben rechts und «Aussehen». Jede Änderung siehst du sofort, und sie gilt nur für dich.

**Elf Designs** stehen zur Wahl:

| Design | So sieht es aus |
| --- | --- |
| Flüssiges Glas | Glas, das auf Wasser schwimmt. Mit jeder erledigten Aufgabe steigt das Wasser in der Kugel. |
| Lichtraum | Eine Wand im Licht einer Lampe. Abgehakt wird mit Lichtschaltern, der Dimmer dreht mit. |
| Abfahrtstafel | Kacheln, Emailschilder, eine Klappanzeige für die Aufgaben und eine Uhr, die stimmt. |
| Schaltplan | Feine Linien auf Rasterpapier, dunkel als Blaupause. Jede Aufgabe ist ein Schalter, die Lampe wird heller. |
| Papier und Stempel | Ein Blatt mit Register, farbige Zettel, ein Notizblock zum Schreiben und ein Datumsstempel. |
| Plakat | Eine grosse Zahl zählt, was heute noch offen ist. Sonst nur klare Linien. |
| Futuristisch | Schwarz mit schillernden Kanten, hell wie Perlmutt. |
| Ästhetisch | Zarte Farben, viel Luft und eine Blüte, die mit jeder erledigten Aufgabe weiter aufgeht. |
| Effizient | Knöpfe wie Tasten, und alles geht mit der Tastatur (siehe unten). |
| Einfach | Eine Aufgabe nach der anderen, gross geschrieben, mit einem grossen Knopf «Fertig». |
| Produktiv | Oben, woran du gerade bist, mit Stoppuhr, darunter die Woche pro PM. |

Jedes Design passt sich an: **deine Farbe**, hell, dunkel oder wie Windows, Schriftgrösse und Schriftart, Hintergrund (vom
Design, einfarbig oder ein eigenes Foto), Ecken, Abstände, Bewegung und starker Kontrast. Farbe, Helligkeit und Ecken merkt sich
das Tool für jedes Design einzeln. Text bleibt bei jeder Farbe gut lesbar. Auch PowerPoint und PDF nehmen deine Farbe an. Willst
du dort immer dieselbe, stellst du sie unter Einstellungen › PowerPoint, PDF fest ein.

**Tasten im Design «Effizient»:** 1 bis 9 hakt die Aufgabe mit dieser Nummer ab, S, W und R öffnen Chat, Was steht an und Trends,
die Buchstaben auf den Tools das passende Tool. Die Leertaste geht ins Eingabefeld, Esc wieder heraus. Beim Schreiben sind die
Tasten ganz normale Tasten.

**Leistung:** Das Wasser im flüssigen Glas zeichnet die Grafikkarte. Nach einer Minute Pause steht es still. Die anderen Designs
kommen ohne aus und sind auf älteren Laptops leichter. Wer es ruhiger mag, stellt die Bewegung auf «Wenig» oder «Keine».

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

**Anhänge** liest das Tool nach dem Holen von selbst. Bei jeder Mail steht, was darin steckt («Preisliste, 60 Artikel, CHF» oder
ein Satz zum Inhalt), und daneben, was dir der Chat abnehmen kann: Preisliste umwandeln, mit der alten vergleichen, Artikel
eröffnen, Positionen als Excel, zusammenfassen. Ein Klick genügt, die Datei holt sich der Chat selbst. Du kannst den Anhang auch
ansehen, etwas dazu fragen, ihn speichern oder in «Dokumente fragen» aufnehmen. Dasselbe steht bei den Aufgaben unter «Was steht
an». Gelesen werden PDF, Word, Excel, CSV, PowerPoint, Bilder, Mails und ZIP. Wer das nicht will, schaltet es unten bei
«Automatisch prüfen» aus und liest Anhänge einzeln.

**Mehr** zeigt pro Mail den Verlauf und die Einordnung. Änderst du Thema oder Wichtigkeit, merkt sich das Tool das für ähnliche
Mails. Der Papierkorb bei einer Aufgabe heisst «das ist keine Aufgabe» und wird ebenfalls gelernt.

**Postfach und Zeitraum** (unten): Zeitraum, Anzahl, Unterordner und das Team-Postfach. Fehlt eures in der Liste,
«Anderes Postfach» wählen und die Adresse eingeben (braucht Leserechte). Mails gehen auch als Datei (.eml, .msg, .txt).

**Automatisch prüfen** (unten): Solange das Tool läuft, schaut der Assistent selbst in dein Postfach, normalerweise alle
3 Stunden zwischen 7 und 17 Uhr von Montag bis Freitag. Er ordnet neue Mails ein, liest die Anhänge, legt Aufgaben an und
meldet Dringendes mit einer Windows-Meldung.

Geholte Mails bleiben da, wenn du das Tool schliesst und wieder öffnest («Stand heute 09:41»).

## Was steht an

Links alle offenen Aufgaben aus Mails, MPT und eigenen Notizen, das Dringendste zuoberst. Rechts die gewählte Aufgabe mit allem,
was dazugehört: Worum es geht, Anhänge, Screenshots und unter **«Das kann ich dir abnehmen»** die passenden Knöpfe, zum Beispiel
Antwort vorschlagen, Preisliste umwandeln oder eine Erinnerung schreiben. Ein Klick darauf öffnet den Chat, und er legt los.

- **Abhaken:** Klick auf den Kreis oder rechts auf «Erledigt». Alles Erledigte findest du über die drei Punkte und kannst es wieder
  öffnen.
- **Ändern:** rechts auf «Ändern»: Text, Frist, PM und Bereich. Deine Fassung bleibt, auch wenn die KI die Mail später nochmals
  einordnet.
- **Filtern:** oben nach PM, unter «Filter» nach Zeit, Bereich und Herkunft, mit Suche.
- **Neue Aufgabe:** «+ Aufgabe» und losschreiben, z.B. «Muster an Meier senden bis Freitag für Ben». Frist und PM erkennt das Tool aus
  dem Satz.
- **PM zuordnen:** Aufgaben ohne PM haben rechts ein Auswahlfeld. Einmal zuordnen, danach kommen Mails desselben Absenders
  automatisch zum richtigen PM.
- **Screenshots:** Aufgabe wählen und Strg + V drücken (Win + Shift + S macht einen Ausschnitt). Die Bilder liegen nur auf dem Laptop
  und werden mit der Aufgabe gelöscht.
- **Drucken, exportieren:** über die drei Punkte als Briefing-PDF (auch nur für einen PM), Liste drucken, als Excel oder für die
  Pendenzen-App.

### MPT einlesen

Oben auf **MPT** klicken oder die kopierten Zeilen direkt in den Chat einfügen. Am genauesten ist es, im MPT die Zeilen zu
markieren und mit Strg + C und Strg + V zu kopieren. Ein Screenshot geht auch, am besten mit der Kopfzeile. In der Vorschau
kannst du Fälligkeit und PM korrigieren und Einträge abwählen.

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

Was du am häufigsten brauchst, steht zuvorderst. Das stellst du unter Einstellungen › Kästchen, Start ein.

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

## Tabelle in Excel

Steht in einer Mail eine Tabelle: ganze Tabelle mit Überschriften markieren, Strg + C, und auf dieser Seite Strg + V. Das
geht auch im Chat, und genauso mit Zellen aus Excel oder einer Webseite. Das Tool weist auf leere Zellen, doppelte Zeilen und
Ausreisser hin. Preise und Mengen werden zu Zahlen, Artikelnummern und EAN bleiben genau so stehen. Herunterladen kannst du die
Tabelle als Excel oder als PDF.

**Screenshot einer Tabelle:** Lässt sich eine Tabelle nicht markieren (Bild in der Mail, Teams, ein Programm ohne Export), mach mit
Win + Shift + S einen Ausschnitt und füge ihn im Chat oder auf dieser Seite mit Strg + V ein. Daraus wird dieselbe Excel. Lange
Listen fotografierst du in mehreren Ausschnitten und gibst alle zusammen: Gleiche Spalten werden eine Tabelle, doppelte Zeilen am
Übergang fallen weg. Am besten klappt es mit den Überschriften im Bild und nicht zu kleiner Schrift. Die Texterkennung kann sich
verlesen, darum die Zahlen kurz mit dem Bild vergleichen. Zellen, die nicht sicher lesbar waren, sind gelb, auch in der Excel, ebenso
EAN mit falscher Prüfziffer. Screenshots gehen auch bei «Preisliste», «Vergleichen» und «Artikel eröffnen». Gelesen wird mit der in
Windows eingebauten Texterkennung, das Bild wird nicht gespeichert.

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
  Zahlen, fällt die Folie weg und du bekommst einen Hinweis. Im Chat genügt «Mach das Jahresgespräch mit Lumina».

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

Datenblätter, Konditionen oder Abläufe hinzufügen (PDF, Word, Excel, CSV, PowerPoint, Text, HTML) und dann ganz normal fragen,
z.B. «Welche Zahlungsbedingungen hat Lumina?». Die Antwort kommt nur aus deinen Dokumenten und nennt die Stelle. Steht es nicht
drin, sagt der Assistent das. Dieselben Fragen gehen auch im Chat, dort auch zu einer Datei, die du nur hineinziehst.

Steht die Antwort in einer Tabelle, kommt sie sofort und ohne KI. Sonst zeigt das Tool zuerst die passenden Stellen, und die KI
schreibt die Antwort darunter. Schläft sie gerade, wartet die Frage, bis sie wach ist. Geht es gar nicht, steht der Grund da, und
die gefundenen Stellen bleiben.

Unter «Ordner und bessere Suche» kannst du einen eigenen Ordner angeben (z.B. auf OneDrive) und nach neuen Dateien suchen lassen.
In einem eigenen Ordner löscht das Tool nie etwas. Mit `ollama pull bge-m3` versteht die Suche auch andere Formulierungen. Kläre
vorher, ob du interne Seiten lokal ablegen darfst, und prüfe Wichtiges kurz an der Quelle.

## Trends

Beim ersten Mal einschalten. Danach liest das Tool einmal am Tag öffentliche Fachseiten und die Liste neu zertifizierter
Smart-Home-Geräte (Matter). Links stehen nur Neuheiten zu Themen, die ein PM laut deiner Zuständigkeitsliste betreut, das Neue
zuoberst. Rechts steht, worum es geht und warum es zu diesem PM passt. Meldungen zu Themen, die niemand betreut, findest du unter
«Filter» bei «Andere Themen».

**Bilder:** Zu jeder Meldung zeigt das Tool das Bild aus dem Artikel, auch auf der Startseite und bei der Aufgabe «Trend prüfen». Es
holt jedes Bild einmal und legt es verkleinert auf dem Laptop ab. Beim ersten Mal dauert das ein paar Minuten. Hat ein Artikel kein
Bild oder ist die Seite gesperrt, bleibt die Zeichnung zum Thema. Die Bilder gehören den Fachseiten und Herstellern: Für DayDeal,
Shop oder Präsentationen bitte die offiziellen Produktbilder vom Lieferanten nehmen.

«… davon schreiben» lässt den Chat eine kurze Nachricht an den PM vorschlagen. «Vormerken» legt beim PM die Aufgabe «Trend prüfen»
mit Bild und Link zum Artikel an, «Nicht interessant» nimmt die Meldung weg. Stimmt ein PM nicht, änderst du ihn rechts und
kannst das gleich für das ganze Thema übernehmen.

Über die drei Punkte siehst du, wer welches Thema bekommt, und ergänzt weitere Seiten mit RSS-Feed oder Wörter, die du nie sehen
willst. Dort lassen sich auch die Bilder ausschalten. Es wird nur gelesen, nichts gesendet. Meldet eine Quelle «Keine
Internetverbindung», blockiert vermutlich das Firmen-Netz den Zugriff, dann die IT fragen.

## Die KI

Sie läuft über Ollama auf diesem Laptop. Solange das Tool offen ist, bleibt sie wach und antwortet sofort. Oben rechts steht, was
sie gerade macht:

- **KI ist wach** oder **KI denkt nach:** alles in Ordnung.
- **KI wacht auf:** Sie wird gerade geladen, das dauert je nach Laptop einige Sekunden bis eine Minute. Du kannst schon fragen, die
  Antwort kommt von selbst.
- **KI schläft:** Du hast sie schlafen gelegt, oder der Arbeitsspeicher wurde knapp. Bei der nächsten Frage wacht sie wieder auf.
- **KI ist aus:** Ollama läuft nicht. Ein Klick auf «KI wecken» startet es. Fehlt Ollama ganz oder ein Modell, steht dort, was zu
  tun ist.

Für Kurzes nimmt das Tool das schnelle Modell (qwen2.5:3b), für Texte und Dokumente das gründliche (qwen2.5:7b). Ist zu wenig Speicher
frei, springt von selbst das schnelle ein. Hast du andere Modelle installiert, kannst du sie unter Einstellungen › Assistent wählen.
Dort stellst du auch ein, ob die KI wach bleiben soll und wie viele Rechenkerne sie nehmen darf. Schliesst du das Tool, gibt es den
Speicher wieder frei, spätestens nach einer Viertelstunde.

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

- **Aussehen:** dasselbe wie hinter deinem Zeichen oben rechts.
- **Kästchen, Start:** Tools in deine Reihenfolge ziehen oder ausblenden (sie stehen dann unter «Weitere»), Karten der Startseite,
  erste Seite nach dem Öffnen und eigene Beispielsätze.
- **PowerPoint, PDF:** Vorlage, Schrift, Farbe, Logo, Fusszeile, Seitenzahlen und Schriftgrösse für alles, was das Tool erstellt.
- **Über mich:** dein Name, deine Aufgabe und eure Firma (wird nie als Lieferant vorgeschlagen). Hier entfernst du auch andere
  Personen.

Diese gelten für alle auf dem Laptop, ausser wo «nur für dich» steht:

- **PMs:** für wen ihr arbeitet, mit Kürzeln und Mailnamen. «Welche davon sind deine?» gilt nur für dich: Startseite und Zahlen in
  der Kopfzeile zeigen dann nur diese PMs. Dazu die Zuständigkeitsliste (Excel, CSV oder PDF mit Code, PM-Kürzel, HerstellerID,
  Artikel, Hersteller, Shop Bezeichnung, Kategorie), damit Mails eines Herstellers und Neuheiten bei den Trends zum richtigen PM
  kommen. Unbekannte Kürzel ordnest du einmal zu. Von Hand zugeordnete Absender haben immer Vorrang.
- **Assistent:** wie ausführlich er antwortet und mit welcher Grussformel seine Antwort-Vorschläge enden (nur für dich). Dazu die KI
  und die Postfächer, in denen der Chat nach Mails sucht.
- **Gedächtnis:** deine Notizen, die Angaben zu Lieferanten und was sich das Tool aus deinen Korrekturen gemerkt hat.

## Was wird gespeichert?

Alles liegt im Ordner `daten/` auf diesem Laptop und nie im Git. Pro Mail nur Mail-ID, Betreff, Absender, Datum, Einordnung,
Stichwörter und Aufgaben, **nie der Mailtext**. Von Anhängen merkt sich das Tool nur Name, Art und Umfang. Inhalt und
Zusammenfassung bleiben im Arbeitsspeicher, ausser du nimmst den Anhang in «Dokumente fragen» auf. Auch Gespräche und Dateien im
Chat sind nach dem Schliessen des Tools weg. Das Gedächtnis und die leere Navision-Vorlage liegen ebenfalls in `daten/`, Dokumente in
`daten/wissen/` oder in deinem eigenen Ordner, Screenshots in `daten/bilder/`, Vorlagen in `vorlagen/`. Profile mit Logo und
Hintergrundbild sowie angefangene Jahresgespräche liegen auch in `daten/`, die Artikelbilder der Trends in `daten/trend_bilder/`. Dateien, aus denen du PowerPoint oder PDF machst,
bleiben nur im Arbeitsspeicher und sind nach dem Schliessen des Tools weg.

## Wenn etwas nicht geht

- **«Das Tool läuft gerade nicht»** oben auf der Seite: start.bat nochmals starten. Die Seite verbindet sich von selbst.
- **«KI ist aus»** oben rechts: darauf klicken und «KI wecken». Alles andere geht trotzdem.
- **«Zu wenig Speicher»:** grosse Programme schliessen. Das Tool nimmt solange das schnelle Modell oder antwortet ohne KI.
- **Die Oberfläche ruckelt:** ein anderes Design wählen (nur «Flüssiges Glas» braucht die Grafikkarte) oder die Bewegung auf «Wenig».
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
gleichzeitigen Zugriffe verträgt.

**Chat:** `verstehen.py` erkennt aus Worten und Dateien, was gemeint ist (ohne KI), `web/r_chat.py` führt es mit denselben Modulen aus
wie die Seiten. `anhang.py` erkennt die Art einer Datei, `mail_anhaenge.py` liest Mail-Anhänge im Hintergrund, `nachschlagen.py` und
`auswerten.py` beantworten Fragen direkt aus Tabellen, `wissen.py` sucht in Dokumenten. `ki.py` hält das Modell wach, weicht bei wenig
Speicher aus und sagt, warum etwas nicht geht.

**Designs:** `web/frontend/src/stile.js` nennt die elf Designs, `stile/<name>.css` bringt Formen und Schrift, `figuren.jsx` und
`helden.jsx` zeichnen das Bild des Tages. Die Farben rechnet `farben.js` aus der gewählten Farbe so aus, dass Text immer lesbar bleibt.
Geladen wird nur das Design, das jemand benutzt. Profile stehen in `profil.py`.

Alle Excel-Dateien bekommen ihr Aussehen aus `excel_stil.py`. Tabellen aus PDFs liest `pdf_tabelle.py`, Tabellen aus Screenshots `bild_tabelle.py`. Die Zielspalten der
Preislisten stehen in `kern.py` bei `ZIELSPALTEN`, die Spalten für das ImportTool in `importtool.py`, die für Navision in
`navision.py` bei `FELDER`. Themen und Suchwörter der Trends stehen in `trend_regeln.py`, die Artikelbilder holt
`trend_bilder.py`. Das Gedächtnis ist in `gedaechtnis.py`. `jahresgespraech_generator.py` läuft auch allein im Terminal.
In `beispiele/` liegen erfundene Beispieldateien.
