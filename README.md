# BikeFit Assistant

Web-App zur Unterstützung beim Bike-Fitting: Videoanalyse der Sitzposition mit Strichmännchen-Overlay,
Vergleich von Anpassungen, SMARTfit-Vermessung und druckbarer Abschlussbericht für den Kunden.

- **Server:** PC im Laden (Python, FastAPI, MediaPipe Pose)
- **Bedienung:** Webbrowser am PC und am iPad Pro (lokales WLAN), keine App-Installation nötig
- **Videoaufnahme:** direkt am iPad mit der eingebauten Kamera

## Ablauf eines Fittings

1. **Kunde** anlegen oder suchen → **Neues Fitting starten**
2. **Fahrrad & Ziele** erfassen
3. **SMARTfit-Vermessung „Vorher“** eintragen
4. **Video aufnehmen** (Ausgangssituation). Das Video wird hochgeladen und automatisch analysiert
   (Fortschrittsbalken auf der Videokarte).
5. Anpassung vornehmen → Bezeichnung (z. B. „Sattel +5 mm“) und Änderung eintragen → neues Video aufnehmen.
   Beliebig oft wiederholen.
6. **Vergleichen:** 2–4 Videos anhaken → nebeneinander abspielen, bildgenau steppen, mit „Synchronisieren“
   alle Videos auf die maximale Kniestreckung ausrichten. Tabelle der Kennwerte mit Δ und Zielbereichen,
   Winkelverlauf über eine Kurbelumdrehung.
7. **SMARTfit-Vermessung „Nachher“** eintragen („Vorher → Nachher übernehmen“ spart Tipparbeit)
8. **Empfehlungen** schreiben → **Abschlussbericht** → „Drucken / als PDF speichern“

Der Bericht enthält Kundendaten, Fahrrad, Ausgangslage, **Bilder mit Overlay aus dem ersten und letzten Video**
(automatisch bei maximaler Kniestreckung; in der Einzelansicht über „Bild für Bericht“ frei wählbar),
Gelenkwinkel vorher/nachher, Winkelverläufe, SMARTfit-Werte vorher/nachher, Liste der Anpassungen und Empfehlungen.

### Gemessene Winkel (Seitenansicht, kameraseitiges Bein)

| Winkel | Punkte | Kennwerte je Kurbelumdrehung |
|---|---|---|
| Knie | Hüfte – Knie – Knöchel | gestreckt (max.), gebeugt (min.) |
| Hüfte | Schulter – Hüfte – Knie | geschlossen (min.), offen (max.) |
| Schulter | Hüfte – Schulter – Ellenbogen | Mittelwert |
| Ellenbogen | Schulter – Ellenbogen – Handgelenk | Mittelwert |
| Fuß / Sprunggelenk | Knie – Knöchel – Fußspitze | bei max. Kniestreckung, Bewegungsumfang |
| Fußwinkel | Ferse → Fußspitze zur Horizontalen | bei max. Kniestreckung |
| Oberkörper | Hüfte → Schulter zur Horizontalen | Mittelwert |

Kurbelumdrehungen werden automatisch erkannt (Maxima des Kniewinkels), alle Kennwerte sind Mittelwerte ± Streuung
über die erkannten Umdrehungen. Die Körperseite wird automatisch erkannt und kann in der Einzelansicht umgeschaltet werden.

### Punkte korrigieren

Die automatische Erkennung setzt manche Gelenke systematisch etwas daneben – vor allem die **Hüfte**
(das Modell schätzt das Hüftgelenk, nicht den Trochanter) und bei weiter Kleidung Schulter und Ellenbogen.
In der Einzelansicht unter **„Punkte korrigieren“** lassen sich die Punkte mit Maus oder Finger verschieben
(eine Lupe zeigt den Bereich unter dem Finger vergrößert):

- **Ganzes Video:** Der Punkt wird in allen Bildern um denselben Betrag verschoben – alle Kennwerte werden neu
  berechnet. Ideal für systematische Abweichungen. Tipp: bei maximaler Kniestreckung korrigieren.
- **Nur dieses Bild:** exakte Position in einem Bild, z. B. für das Berichtsbild.

Korrekturen bleiben beim Seitenwechsel und bei „Erneut analysieren“ erhalten und lassen sich jederzeit zurücksetzen.

### Display-PC

Ein zweiter Bildschirm (z. B. Fernseher vor dem Trainer) kann die Analyse groß anzeigen. Am Tablet oder
Analyse-PC wird gesteuert – Abspielen, Pausieren, bildweises Steppen und Tempo übernimmt das Display sofort.

1. *Einstellungen → Displays*: Display anlegen, Link kopieren (der Schlüssel wird nur einmal angezeigt).
2. Link am Display-PC öffnen. Der Browser merkt sich die Anmeldung; danach reicht `https://<server>/display.html`.
   Vollbild per Doppelklick. Unter Windows z. B. als Autostart im Kiosk-Modus:
   `chrome.exe --kiosk --app=https://bikefit.example.de/display.html`
3. In der Video- oder Vergleichsansicht **„Auf Display zeigen“** wählen. Das Display bleibt beim Wechsel zwischen
   Ansichten verbunden, bis „Anzeige beenden“ gewählt wird.

Das Display darf nur die gerade gezeigten Videos abrufen – keine Kundenliste, keine Berichte. „Neuer Schlüssel“
oder „Löschen“ trennt es sofort.

### Als App installieren

- **iPad/iPhone:** in Safari *Teilen → Zum Home-Bildschirm*
- **Windows/Android:** in Chrome oder Edge *App installieren* (Symbol in der Adressleiste oder *Mein Konto → App installieren*)

Die Installation setzt HTTPS voraus (z. B. über den Nginx Proxy Manager). Die Anmeldung gilt in der App getrennt
vom Browser – einmal in der App anmelden.

### Tipps für gute Aufnahmen

- iPad auf Stativ, **exakt seitlich**, Kamera etwa auf Höhe des Tretlagers / der Hüfte, ca. 3 m Abstand
- Fahrer und komplettes Rad im Bild, Querformat
- Kamera-Einstellung **1080p / 60 fps** (Einstellungen → Kamera → Video aufnehmen)
- 10–20 Sekunden bei gleichmäßiger Trittfrequenz aufnehmen
- Gute, gleichmäßige Beleuchtung, ruhiger Hintergrund, eng anliegende Kleidung

## Installation

Voraussetzung: **Python 3.10–3.12** (Windows: von python.org, beim Installieren „Add to PATH“ anhaken).

**Windows:** Doppelklick auf `start.bat`.
**Linux/macOS:** `./start.sh`

Beim ersten Start wird eine Python-Umgebung (`.venv`) erstellt und alles installiert, beim ersten Analysieren
wird das Posen-Modell (~9 MB) nach `models/` geladen. Danach läuft alles offline.

Manuell:

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt     # Windows: .venv\Scripts\pip ...
.venv/bin/python run.py
```

Nach dem Start zeigt die Konsole die Adressen an, z. B.

```
am PC:      http://localhost:8000
am iPad:    http://192.168.1.20:8000
```

**iPad:** Adresse in Safari öffnen → Teilen → „Zum Home-Bildschirm“. Dann startet die App wie eine normale App im Vollbild.

**Windows-Firewall:** Beim ersten Start den Zugriff für „Private Netzwerke“ erlauben, sonst erreicht das iPad den PC nicht.
Dem PC im Router am besten eine feste IP-Adresse geben.

HTTPS ist nicht nötig (die Aufnahme nutzt die Kamera-App des iPads). Optional: `pip install cryptography`,
`python scripts/make_cert.py`, dann `python run.py --https`.

## Benutzer & Anmeldung

Alle Daten sind nur nach Anmeldung erreichbar (auch Videos und Bilder).

- **Erster Start:** Ist noch kein Benutzer vorhanden, zeigt die App die Einrichtung des ersten Administrators.
  Alternativ wird er über die Umgebungsvariablen `BIKEFIT_ADMIN_USER` / `BIKEFIT_ADMIN_PASSWORD` angelegt
  (nur wenn es noch keinen Benutzer gibt). **Wenn die App aus dem Internet erreichbar ist, den Administrator vorher
  anlegen**, damit niemand anderes die Einrichtung übernehmen kann.
- **Rollen:** *Administrator* (alles, inkl. Menü „Benutzer“) und *Fitter* (Kunden, Fittings, Videos, Berichte).
- **Benutzer** (nur Admin): anlegen, umbenennen, Rolle ändern, deaktivieren, Passwort zurücksetzen, löschen.
  Es bleibt immer mindestens ein aktiver Administrator.
- **Mein Konto** (Klick auf den eigenen Namen): Passwort ändern – andere Geräte werden dabei abgemeldet.
- Anmeldung bleibt 30 Tage gültig (`BIKEFIT_SESSION_DAYS`), praktisch für das iPad.
- Nach 5 Fehlversuchen wird die Anmeldung für 5 Minuten gesperrt.
- Bei neuen Fittings wird der angemeldete Benutzer automatisch als Fitter eingetragen.

## Betrieb im Container (Docker / Unraid)

Das Image enthält alles inkl. Posen-Modelle (läuft offline). Daten und Konfiguration liegen in zwei Volumes:

| Pfad im Container | Inhalt | Unraid-Vorschlag |
|---|---|---|
| `/data` | Datenbank und Videos – **regelmäßig sichern** | `/mnt/user/appdata/bikefit/data` |
| `/config` | `settings.json`, `measurements.json`, `metrics.json`, `assets/` | `/mnt/user/appdata/bikefit/config` |

Fehlende Konfigurationsdateien werden beim Start mit Standardwerten angelegt. Alles, was auf der Seite
**Einstellungen** geändert wird (Logo, eigene CSS-Dateien, SMARTfit-Felder, Kennwerte), landet ebenfalls in `/config`.

| Umgebungsvariable | Standard | Bedeutung |
|---|---|---|
| `PUID` / `PGID` | `99` / `100` | Dateirechte (Unraid: nobody/users) |
| `BIKEFIT_ADMIN_USER` / `BIKEFIT_ADMIN_PASSWORD` | `admin` / – | erster Administrator (nur beim allerersten Start) |
| `FORWARDED_ALLOW_IPS` | `*` | Proxys, deren `X-Forwarded-*`-Headern vertraut wird |
| `BIKEFIT_SESSION_DAYS` | `30` | Gültigkeit der Anmeldung |
| `TZ` | – | Zeitzone, z. B. `Europe/Berlin` |

### Variante A – fertiges Image über GitHub (empfohlen für Unraid)

1. Projekt in ein GitHub-Repository hochladen. Der Workflow `.github/workflows/docker.yml` baut bei jedem Push auf
   `main` das Image `ghcr.io/<github-name>/bikefit-assistant:latest`.
   Bei einem privaten Repository das Paket unter *GitHub → Packages → Package settings* auf „Public“ stellen
   oder in Unraid die Registry-Anmeldung hinterlegen.
2. Die Datei `unraid/bikefit.xml` nach
   `/boot/config/plugins/dockerMan/templates-user/my-bikefit.xml` kopieren.
3. Unraid → *Docker → Add Container* → Template „bikefit“ wählen, Admin-Passwort setzen, *Apply*.

### Variante B – direkt auf dem Unraid-Server bauen

Projektordner z. B. nach `/mnt/user/appdata/bikefit/src` kopieren, dann im Unraid-Terminal:

```bash
cd /mnt/user/appdata/bikefit/src
docker compose up -d --build      # oder mit dem Plugin "Compose Manager"
```

Vorher in `docker-compose.yml` `BIKEFIT_ADMIN_PASSWORD` setzen. Updates: neuen Code kopieren und den Befehl wiederholen.

### Nginx Proxy Manager (SSL)

1. *Proxy Hosts → Add Proxy Host*: Domain z. B. `bikefit.example.de`, Scheme `http`,
   Forward Hostname/IP = IP des Unraid-Servers, Forward Port `8000`. „Block Common Exploits“ an.
2. Reiter *SSL*: Let's-Encrypt-Zertifikat anfordern, „Force SSL“ und „HTTP/2“ an.
3. Reiter *Advanced* – wichtig für große Video-Uploads vom iPad:

   ```nginx
   client_max_body_size 2G;
   proxy_request_buffering off;
   proxy_read_timeout 600s;
   proxy_send_timeout 600s;
   ```

Hinweise:

- Liegt NPM im selben Docker-Netzwerk, kann statt der IP auch der Containername `bikefit` verwendet werden.
- Ist Port 8000 nur im LAN erreichbar, kann `FORWARDED_ALLOW_IPS=*` bleiben. Sonst die IP des NPM-Containers
  eintragen (sonst könnten Clients ihre IP für die Fehlversuch-Sperre fälschen).
- Das iPad kann wahlweise über die Domain (HTTPS) oder direkt im LAN über `http://<unraid-ip>:8000` zugreifen.
  Für die Domain im LAN ggf. im Router/DNS (z. B. Pi-hole, AdGuard) die Domain auf den NPM zeigen lassen.
- Der Server antwortet nicht auf Anfragen aus dem Internet, solange NPM nicht entsprechend freigegeben ist.
  Wer die App nur im Laden nutzt, sollte sie nicht öffentlich erreichbar machen (oder per NPM-Access-List auf das
  LAN beschränken).
- Display-PC: Die Live-Verbindung nutzt Server-Sent Events über normales HTTPS – „Websockets Support“ ist
  nicht nötig. Der Server sendet alle 15 s ein Lebenszeichen, damit NPM die Verbindung nicht schließt.
- Leistung: Die Analyse nutzt die CPU (ca. 2–4 Kerne). Wer sie begrenzen möchte: Unraid → Container → *CPU Pinning*.

## Anpassen

Die meisten Anpassungen erledigen Admins direkt in der App unter **Einstellungen**:

| Bereich | Was |
|---|---|
| Allgemein | Shop-Name, Adresse & Kontakt (Kopfzeile und Bericht), Standardsprache, Logo hochladen, CSS für Theme (`theme.css`) und Bericht (`report.css`) bearbeiten bzw. zurücksetzen |
| Fitting | Genauigkeit vs. Tempo der Analyse (Modell `lite`/`full`/`heavy`), Gruppen und Felder der SMARTfit-Vermessung, Kennwerte mit Bezeichnung und Erklärung, Kennwerte ausblenden, **Radtypen** mit eigenen Zielbereichen (grün/orange/rot) und Bemerkungen anlegen, sortieren, löschen |

Gespeichert wird im Konfigurationsordner (`BIKEFIT_CONFIG_DIR`, lokal standardmäßig `data/config/`, im Container `/config`).
Die Dateien in `config/` im Projekt sind nur die Standardwerte.

**Sprache:** Deutsch und Englisch. Jede:r kann die Sprache unter *Mein Konto* (oder auf der Anmeldeseite) wählen;
ohne Auswahl gilt die Standardsprache aus den Einstellungen. Bezeichnungen von Feldern und Kennwerten werden in beiden
Sprachen gepflegt. Weitere Sprachen: Datei in `frontend/js/i18n/` (Vorlage `en.js`) anlegen, in `i18n/index.js` und
`backend/app/config.py` (`LANGUAGES`) eintragen.

Für tiefere Änderungen am Code:

| Was | Wo |
|---|---|
| Layout der Oberfläche | `frontend/css/app.css`, Ansichten in `frontend/js/views/` |
| Aufbau des Berichts | `frontend/js/views/report.js` |
| Texte der Oberfläche | `frontend/js/i18n/de.js`, `en.js` |
| Mitgeliefertes Logo & Icons | Vorlagen in `branding/`, danach `python scripts/make_icons.py` (erzeugt `frontend/assets/`) |

**Radtypen & Zielbereiche:** Mitgeliefert sind Rennrad (Endurance), Rennrad (Race), Gravel, Triathlon / Zeitfahren,
Mountainbike und Trekking / City. Welche Zielbereiche gelten, richtet sich nach dem im Fitting gewählten Radtyp; der
erste Radtyp der Liste ist der Standard (z. B. für Fittings ohne Radtyp). Die Startwerte sind teils durch Studien
belegt (Kniewinkel, Oberkörper beim Zeitfahren), teils übliche Praxis-Richtwerte – Quellen und Einordnung stehen im
Bemerkungsfeld jedes Radtyps. Sie sollten an deine Fitting-Philosophie angepasst werden.

## Architektur

```
backend/app/            Python-Server (FastAPI)
  main.py               App, liefert frontend/ aus
  api/routes.py         REST-API unter /api
  db.py                 SQLite (data/bikefit.sqlite3)
  auth.py               Benutzer, Passwörter, Sitzungen
  api/auth_routes.py    Anmeldung und Benutzerverwaltung
  api/admin_routes.py   Einstellungen (nur Admins)
  api/display_routes.py Display-PC: Anmeldung per Schlüssel, Live-Verbindung, Steuerung
  display.py            Schlüssel und Verteilung des Zustands an die Displays
  i18n.py               Sprache je Anfrage, englische Fehlermeldungen
  worker.py             Hintergrund-Analyse (Warteschlange)
  pose/                 Posen-Erkennung (MediaPipe; austauschbar über PoseEstimator)
  analysis/
    media.py            Umwandlung in H.264-MP4 (ffmpeg wird mitgeliefert)
    angles.py           Glättung, Winkel, Kurbelumdrehungen, Kennwerte
    pipeline.py         Ablauf je Video, Standbilder für den Bericht
    corrections.py      manuelle Korrekturen der Gelenkpunkte
    render.py           Overlay für Berichtsbilder
frontend/               Web-Oberfläche (HTML/CSS/JS ohne Build-Schritt)
  js/i18n/              Übersetzungen (de.js, en.js)
  js/editor.js          Punkte verschieben (Maus/Finger, Lupe)
  js/cast.js            „Auf Display zeigen“ (Steuerung)
  display.html, js/display.js   Anzeige am Display-PC
  manifest.webmanifest, sw.js   Installation als App
config/                 Einstellungen (JSON, Standardwerte)
Dockerfile, docker/     Container-Image
docker-compose.yml      Beispiel für Docker Compose
unraid/bikefit.xml      Unraid-Template
data/                   Datenbank und Videos (nicht im Git, regelmäßig sichern!)
tests/                  python -m unittest discover tests
```

Je Video werden in `data/videos/<id>/` gespeichert: Original, `video.mp4` (Browser-Version), `pose.json`
(Gelenkpunkte je Bild), `analysis.json` (Winkel, Umdrehungen, Kennwerte), `thumb.jpg` und ggf.
`corrections.json` (manuelle Korrekturen).

## Google Coral

Für diese Anwendung bringt der Coral-Beschleuniger wenig:

- Die Analyse läuft nach der Aufnahme auf dem PC; MediaPipe schafft auf einer normalen CPU ca. 15–40 Bilder/s,
  ein 15-s-Video mit 60 fps ist also in etwa 0,5–1 Minute fertig.
- Die für Coral verfügbaren Modelle (MoveNet/PoseNet) erkennen nur 17 Punkte **ohne Ferse und Fußspitze** –
  der Fußwinkel wäre damit nicht messbar, und die Genauigkeit ist geringer als bei MediaPipe BlazePose.

Die Posen-Erkennung ist über `backend/app/pose/base.py` austauschbar, ein Coral-Backend ließe sich bei Bedarf ergänzen.

## Ideen für spätere Versionen

- Frontalansicht: Knie-Tracking (Knieachse über dem Fuß), Beckenschiefstand
- Marker-Erkennung (Klebepunkte an den Gelenken) für noch genauere Messungen
- Import von SMARTfit-Exportdateien
- PDF-Erzeugung auf dem Server und Versand per E-Mail

## Lizenz

Copyright © 2026 Jan-Hendrik Briese

Der Quellcode steht unter der **GNU Affero General Public License v3.0** ([LICENSE](LICENSE)).
Kurz gesagt: Du darfst die Software frei nutzen, verändern und weitergeben – auch im eigenen Laden.
Wer eine veränderte Version anderen zur Verfügung stellt (auch nur als Web-Dienst über das Netzwerk),
muss deren Quellcode unter derselben Lizenz offenlegen.

Ausgenommen sind Name und Logo „BikeFit Assist“, siehe [branding/README.md](branding/README.md).

Verwendete Komponenten (eigene Lizenzen): MediaPipe und Posen-Modelle (Apache 2.0), FastAPI (MIT),
OpenCV (Apache 2.0), NumPy/SciPy (BSD), Pillow (MIT-CMU), FFmpeg über imageio-ffmpeg (LGPL/GPL).
