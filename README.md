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

Fehlende Konfigurationsdateien werden beim Start mit Standardwerten angelegt.
Eigenes Logo: Datei nach `/config/assets/logo.png` legen und in `/config/settings.json` `"logo": "custom/logo.png"` eintragen.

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
2. In `unraid/bikefit.xml` `OWNER` durch den GitHub-Namen ersetzen und die Datei nach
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
- Leistung: Die Analyse nutzt die CPU (ca. 2–4 Kerne). Wer sie begrenzen möchte: Unraid → Container → *CPU Pinning*.

## Anpassen

| Was | Wo |
|---|---|
| Shop-Name, Adresse, Logo im Bericht | `config/settings.json`, Logo-Datei in `frontend/assets/` |
| Felder der SMARTfit-Vermessung | `config/measurements.json` |
| Kennwerte & Zielbereiche (grün/orange/rot) | `config/metrics.json` |
| Farben, Schrift, Abstände | `frontend/css/theme.css` |
| Layout der Oberfläche | `frontend/css/app.css`, Ansichten in `frontend/js/views/` |
| Layout des Berichts / Druck | `frontend/css/report.css`, `frontend/js/views/report.js` |
| Genauigkeit vs. Tempo der Analyse | `config/settings.json` → `pose.model`: `lite`, `full` (Standard), `heavy` |

Änderungen an `frontend/` und den JSON-Dateien in `config/` (außer `settings.json`) wirken nach einem Neuladen im Browser,
Änderungen an `settings.json` nach einem Neustart des Servers.

Die Zielbereiche in `metrics.json` sind übliche Richtwerte für Rennrad/Straße und sollten an Ihre Fitting-Philosophie
angepasst werden.

## Architektur

```
backend/app/            Python-Server (FastAPI)
  main.py               App, liefert frontend/ aus
  api/routes.py         REST-API unter /api
  db.py                 SQLite (data/bikefit.sqlite3)
  auth.py               Benutzer, Passwörter, Sitzungen
  api/auth_routes.py    Anmeldung und Benutzerverwaltung
  worker.py             Hintergrund-Analyse (Warteschlange)
  pose/                 Posen-Erkennung (MediaPipe; austauschbar über PoseEstimator)
  analysis/
    media.py            Umwandlung in H.264-MP4 (ffmpeg wird mitgeliefert)
    angles.py           Glättung, Winkel, Kurbelumdrehungen, Kennwerte
    pipeline.py         Ablauf je Video, Standbilder für den Bericht
    render.py           Overlay für Berichtsbilder
frontend/               Web-Oberfläche (HTML/CSS/JS ohne Build-Schritt)
config/                 Einstellungen (JSON, Standardwerte)
Dockerfile, docker/     Container-Image
docker-compose.yml      Beispiel für Docker Compose
unraid/bikefit.xml      Unraid-Template
data/                   Datenbank und Videos (nicht im Git, regelmäßig sichern!)
tests/                  python -m unittest discover tests
```

Je Video werden in `data/videos/<id>/` gespeichert: Original, `video.mp4` (Browser-Version), `pose.json`
(Gelenkpunkte je Bild), `analysis.json` (Winkel, Umdrehungen, Kennwerte), `thumb.jpg`.

## Google Coral

Für diese Anwendung bringt der Coral-Beschleuniger wenig:

- Die Analyse läuft nach der Aufnahme auf dem PC; MediaPipe schafft auf einer normalen CPU ca. 15–40 Bilder/s,
  ein 15-s-Video mit 60 fps ist also in etwa 0,5–1 Minute fertig.
- Die für Coral verfügbaren Modelle (MoveNet/PoseNet) erkennen nur 17 Punkte **ohne Ferse und Fußspitze** –
  der Fußwinkel wäre damit nicht messbar, und die Genauigkeit ist geringer als bei MediaPipe BlazePose.

Die Posen-Erkennung ist über `backend/app/pose/base.py` austauschbar, ein Coral-Backend ließe sich bei Bedarf ergänzen.

## Ideen für spätere Versionen

- Frontalansicht: Knie-Tracking (Knieachse über dem Fuß), Beckenschiefstand
- Manuelle Korrektur einzelner Gelenkpunkte, Marker-Erkennung (Klebepunkte)
- Import von SMARTfit-Exportdateien
- PDF-Erzeugung auf dem Server und Versand per E-Mail
