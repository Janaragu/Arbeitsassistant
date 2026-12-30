"""
pdfium.py – PDFs öffnen, zeichnen und zusammenfügen, immer nur eine Anfrage aufs Mal

PDFium verträgt keine gleichzeitigen Zugriffe: Lädt der Browser mehrere Vorschaubilder miteinander, stürzt ohne dieses
Schloss der ganze Server ab. Darum geht jeder Zugriff durch «dokument()», das am Schluss auch alles sauber schliesst.
"""

import threading
from contextlib import contextmanager

SCHLOSS = threading.RLock()


@contextmanager
def dokument(daten=None):
    """PDF (Bytes) öffnen, ohne Angabe ein neues leeres."""
    with SCHLOSS:
        import pypdfium2
        doc = pypdfium2.PdfDocument.new() if daten is None else pypdfium2.PdfDocument(daten)
        try:
            yield doc
        finally:
            doc.close()
