# app.py - Weboberfläche für Märklin Gleisbox + MS2 (CS2-CAN-Protokoll)
# Die MS2 ist Master. Der Pi löst KEINE Discovery/Bind-Vorgänge aus,
# sondern liest Protokoll und Adresse passiv aus den MS2-Fahrbefehlen.
# Die Lokliste wird serverseitig in loks.json gespeichert.
# Lichtschranken an GPIO17 (Pin 11) und GPIO27 (Pin 13): Beim Auslösen werden die
# aktuell fahrenden Loks angehalten (Fahrstufe 0).
# Pendelbetrieb (in der Weboberfläche ein-/ausschaltbar): Nach dem Halt wartet die
# Lok SHUTTLE_WAIT Sekunden und fährt dann mit gleicher Fahrstufe in Gegenrichtung.
