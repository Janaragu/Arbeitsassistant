"""
mail_arbeit.py – KI-Einordnung im Hintergrund (ohne Oberfläche, ohne Outlook)

Die Mails werden sofort mit Regeln angezeigt; dieser Auftrag ordnet danach Mail für Mail mit der lokalen KI ein
und legt das Ergebnis in `ergebnisse` ab. Die Seite holt die Ergebnisse bei jeder Aktualisierung ab.

Wichtig: Der Hintergrund-Thread spricht NIE mit Outlook (COM-Objekte gehören zum Thread der Seite).
Mailtext und Zusammenhang werden deshalb vorher auf der Seite gelesen und hier nur übergeben. Sind Anhänge dabei, wartet er kurz,
bis mail_anhaenge.py sie gelesen hat: Mit «Preisliste, 24 Artikel» ordnet die KI besser ein.
"""

import threading
import time

import anhang
import ki
import mail_anhaenge
import mail_logik
import pendenzen


class KiAuftrag:
    def __init__(self, auftraege):
        """auftraege: [(mail, verlauf_text)] – Verlauf aus mail_logik.verlauf_fuer_ki(), im Seiten-Thread gelesen."""
        self.auftraege = list(auftraege)
        self.gesamt = len(self.auftraege)
        self.erledigt = 0
        self.aktuell = ""
        self.ergebnisse = {}           # mail_id -> Einordnung
        self.sekunden = []             # Dauer pro Mail
        self.fehler = None
        self.abbrechen = False
        self.fertig = self.gesamt == 0
        self._thread = None

    def starten(self):
        if self.gesamt and self._thread is None:
            self._thread = threading.Thread(target=self._lauf, name="ki-mail-einordnen", daemon=True)
            self._thread.start()
        return self

    def _lauf(self):
        with ki.im_hintergrund():                               # Fragen von dir gehen vor
            self._alle()

    def _alle(self):
        try:
            for mail, kontext in self.auftraege:
                if self.abbrechen:
                    break
                self.aktuell = mail.betreff or "(ohne Betreff)"
                start = time.time()
                anhaenge = anhang.fuer_ki(mail_anhaenge.warten(mail.id, 20))
                e = mail_logik.einordnen(mail, kontext + ("\n\n" + anhaenge if anhaenge else ""))
                pendenzen.mail_speichern(mail, e["kategorie"], e["prio"], e["aufgaben"], e.get("wer"), e.get("stichworte"))
                e["aufgaben"] = pendenzen.aufgaben_der_mail(mail.id)
                e["sekunden"] = round(time.time() - start, 1)
                self.sekunden.append(e["sekunden"])
                self.ergebnisse[mail.id] = e
                self.erledigt += 1
        except Exception as fehler:  # noqa: BLE001 – Fehler auf der Seite anzeigen, nicht verschlucken
            self.fehler = str(fehler)
        finally:
            self.aktuell = ""
            self.fertig = True

    @property
    def laeuft(self):
        return not self.fertig

    @property
    def schnitt(self):
        return round(sum(self.sekunden) / len(self.sekunden), 1) if self.sekunden else None
