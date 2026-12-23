# BikeFit Assistant

Web app supporting bike fitting: video analysis of the riding position with a stick figure overlay,
comparison of adjustments, SMARTfit measurements and a printable final report for the customer.

- **Server:** PC in the shop (Python, FastAPI, MediaPipe Pose)
- **Operation:** web browser on the PC and the iPad Pro (local Wi-Fi), no app installation required
- **Video recording:** directly on the iPad with the built-in camera
- **Languages:** English and German included, more can be added in the app

## Workflow of a fitting

1. Create or find a **customer** → **Start new fitting** – or start with a **SMARTfit report** (see below)
2. Enter **bike & goals**
3. Enter the **SMARTfit measurements “Before”**
4. **Record a video** (baseline). The video is uploaded and analysed automatically
   (progress bar on the video card).
5. Make an adjustment → enter a name (e.g. “Saddle +5 mm”) and the change → record a new video.
   Repeat as often as you like.
6. **Compare:** tick 2–4 videos → play them side by side, step frame by frame, align all videos to the
   maximum knee extension with “Synchronise”. Table of metrics with Δ and target ranges,
   angle curves over one pedal stroke.
7. Enter the **SMARTfit measurements “After”** (copying “Before” to “After” saves typing)
8. Write **recommendations** → **final report** → print, save as PDF or send by e-mail

The report contains customer data, bike, initial situation, **images with overlay from the first and last video**
(automatically at maximum knee extension; any other frame can be chosen in the single video view),
joint angles before/after, angle curves, SMARTfit values before/after with the geometry drawing, the list of
adjustments and recommendations.

**Geometry drawing:** the fitting and the report show a side view of the bike with the four SMARTfit measuring
points (1 seat height, 2 saddle position, 3 seat length, 4 bar height), numbered like the fields in the table. The
saddle and grip position is drawn to scale from the values (*After*, otherwise *Before*; the frame is a generic one);
if both exist, the initial position is drawn dashed. The drawing updates while the values are typed in.

The PDF is created by the server (same content, colours of the theme). On the iPad/iPhone, the installed web app
cannot print a page – there the button **“PDF: print / share”** opens the share sheet (print, save to Files, AirDrop …).
**“Send by e-mail”** appears once a mail server is set up under Settings → General; it sends the PDF, by default to the
customer's address.

Videos of the side view and from behind are listed separately in the fitting (tabs); comparisons always use
one camera view.

### Body measurements

The customer data has fields for the points of the SMARTfit Q4 BodyScan: inseam, sternal notch height, arm length, lower leg
length, shoulder width and sit bone distance. Extended points (hip, knee and ankle height, upper arm, forearm) can be switched
on under **Settings → Fitting**; values already entered are always shown. Except for body height, weight and inseam, which
belong to the personal data, the values require the consent to SMARTfit measurements.

### Starting from a SMARTfit report

**Import SMARTfit report** (customer list or customer page) reads the fitting report saved from SMARTfit as a PDF
(German reports). A preview shows what is taken over before anything is saved; the PDF itself is not stored.

- **Customer:** new customer, the customer with the same name (suggested), or any other customer. For an existing
  customer, the values to take over can be ticked; contact data and remarks stay as they are.
- **Body measurements:** height, weight and the BodyScan points (sit bone width is converted from cm to mm).
- **Fitting:** date of the report, bike type matching the SMARTfit bike profile, bike model from the file name
  (`<Name>_<date>_<bike>.pdf`). The seat position goes into the group **SMARTfit seat position** (mm, measured the SMARTfit
  way, e.g. to the middle of the saddle): initial measurement → *Before*, final measurement → *After*. The recommendation
  and the advisor are added to the internal notes.

The four seat position fields are needed by the import: they can be renamed and moved in the settings, but not deleted.

### Measured angles (side view, leg facing the camera)

| Angle | Points | Metrics per pedal stroke |
|---|---|---|
| Knee | hip – knee – ankle | extended (max.), flexed (min.) |
| Hip | shoulder – hip – knee | closed (min.), open (max.) |
| Shoulder | hip – shoulder – elbow | mean |
| Elbow | shoulder – elbow – wrist | mean |
| Foot / ankle | knee – ankle – toe | at max. knee extension, range of motion |
| Foot angle | heel → toe relative to horizontal | at max. knee extension |
| Torso | hip → shoulder relative to horizontal | mean |

Pedal strokes are detected automatically (maxima of the knee angle); all metrics are means ± spread over the
detected strokes. The side of the body is detected automatically and can be switched in the single video view.

### View from behind (hip movement)

Choose the camera view **“From behind”** before recording. Both sides of the body are drawn, with the tilt of the pelvis
and shoulder lines. Metrics are means ± spread over the detected pedal strokes:

| Metric | Meaning |
|---|---|
| Pelvic tilt range | difference between the largest tilt to the left and to the right |
| Pelvic obliquity | mean tilt; positive = right side lower |
| Pelvic drop left / right | largest tilt to each side |
| Sideways hip movement | movement of the hip centre in % of the hip width |
| Shoulder tilt range | like the pelvis, for the shoulders |

Steps are counted separately per view, only videos with the same view can be compared, and the report gets its own
section. A video recorded with the wrong setting can be switched in the single video view.

**Accuracy:** the hip points are estimates of the pose model, and one camera cannot tell tilting from rotation. Random
errors raise the ranges by about 1°. Use the values for before/after comparisons with an unchanged camera; there are no
target ranges by default. Place the camera exactly behind the bike at saddle height, level, on a tripod.

### Correcting points

Automatic detection places some joints consistently a little off – above all the **hip** (the model estimates
the hip joint, not the trochanter) and, with loose clothing, shoulder and elbow. In the single video view,
**“Correct points”** lets you move the points with mouse or finger (a loupe magnifies the area under the finger; on
tablets it is larger and shows more of the picture):

- **Whole video:** the point is moved by the same amount in all frames – all metrics are recalculated.
  Ideal for systematic deviations. Tip: correct at maximum knee extension.
- **This frame only:** exact position in one frame, e.g. for the report image.

Corrections survive switching sides and re-analysing, and can be reset at any time. Leaving the editing or the page
with corrected points that have not been saved yet asks first.

### Display PC

A second screen (e.g. a TV in front of the trainer) can show the analysis in large. It is controlled from the
tablet or analysis PC – the display immediately follows playing, pausing, stepping and speed.

1. *Settings → Displays*: create a display and copy the link (the key is shown only once).
2. Open the link on the display PC. The browser remembers the sign-in; afterwards `https://<server>/display.html`
   is enough. Double-click for full screen. On Windows, e.g. as autostart in kiosk mode:
   `chrome.exe --kiosk --app=https://bikefit.example.com/display.html`
3. Choose **“Show on display”** in the video or comparison view. The display stays connected when you switch
   between views until you stop showing.

The display can only access the videos currently shown – no customer list, no reports. Creating a new key or
deleting the display disconnects it immediately.

### Installing as an app

- **iPad/iPhone:** in Safari *Share → Add to Home Screen*
- **Windows/Android:** in Chrome or Edge *Install app* (symbol in the address bar or *My account → Install app*)

Installation requires HTTPS (e.g. via Nginx Proxy Manager). The app has its own sign-in, separate from the
browser – sign in once inside the app.

### Tips for good recordings

- iPad on a tripod, **exactly from the side**, camera at about the height of the bottom bracket / hip, about 3 m away
- Rider and complete bike in the picture, landscape format
- Camera setting **1080p / 60 fps** (Settings → Camera → Record Video)
- Record 10–20 seconds at a steady cadence
- Good, even lighting, calm background, close-fitting clothing

## Data protection

These functions support compliance with the GDPR; they do not replace legal advice. Have the wording of the consent
form checked by your data protection officer or a lawyer (complaints and injuries are health data, Art. 9 GDPR).

**Consent** is asked for separately for: personal data (required for a fitting), SMARTfit measurements, video recordings
and training of staff. On the customer page you can

- send a **personal link** by e-mail – from the app (SMTP) or via your mail program,
- show the link as a large **QR code** on the tablet; the customer scans it and decides on their own phone,
- have the form filled in **on the device** in the shop,
- **print** the form and enter the signed original (or a withdrawal).

Every decision is stored with date, name and the exact wording. It can be printed, saved as a PDF or sent to the customer
by e-mail as a PDF (requires a mail server in the settings) – by staff and by the customer via the personal link. Links are valid for 30 days; once answered, the customer
can use the link to change or withdraw the consent at any time. Without any decision the app shows a notice; after
a purpose has been declined or withdrawn, the server refuses new measurements or videos and offers to delete existing
ones. Customers with consent to training can be filtered in the customer list.

**Data export:** a ZIP file per customer with a readable page, all data as JSON, videos and consents. It also contains
internal notes. Check the identity of the person first.

**Deletion** requires typing the customer's name and is final: database entries (overwritten, not just released), videos,
analyses, images and consents. **Not covered:** backups of the data folder (e.g. on Unraid), files already exported or
printed, and sent e-mails. Limit how long backups are kept, and delete the customer again after restoring one.

**Setup:** *Settings → General* – shop name, address and contact are mandatory in the form; also the address of the app,
operator of the server (if hosted externally), retention period, supervisory authority, privacy policy and mail server.
With an external operator named, the consent form states that the data is stored there on behalf of the shop; you need a
data processing agreement with the operator (Art. 28 GDPR). The SMTP password is stored in `<config>/secrets.json`,
readable only by the app user, and is never returned by the app.

Customers can open links at home only if the address is reachable from the internet. See
[Making only the consent page public](#making-only-the-consent-page-public).

## Installation

Requirement: **Python 3.10–3.12** (Windows: from python.org, tick “Add to PATH” during installation).

**Windows:** double-click `start.bat`.
**Linux/macOS:** `./start.sh`

The first start creates a Python environment (`.venv`) and installs everything; the first analysis downloads the
pose model (~9 MB) to `models/`. After that everything runs offline.

Manually:

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt     # Windows: .venv\Scripts\pip ...
.venv/bin/python run.py
```

After starting, the console shows the addresses, e.g.

```
on the PC:    http://localhost:8000
on the iPad:  http://192.168.1.20:8000
```

**iPad:** open the address in Safari → Share → “Add to Home Screen”. The app then starts full screen like a normal app.

**Windows firewall:** allow access for “Private networks” on the first start, otherwise the iPad cannot reach the PC.
It is best to give the PC a fixed IP address in the router.

HTTPS is not required (recording uses the iPad's camera app). Optional: `pip install cryptography`,
`python scripts/make_cert.py`, then `python run.py --https`.

## Users & sign-in

All data is only accessible after signing in (including videos and images).

- **First start:** if there is no user yet, the app shows the setup of the first administrator.
  Alternatively, it is created from the environment variables `BIKEFIT_ADMIN_USER` / `BIKEFIT_ADMIN_PASSWORD`
  (only if there are no users yet). **If the app is reachable from the internet, create the administrator
  beforehand** so that nobody else can take over the setup.
- **Roles:** *Administrator* (everything, incl. users and settings) and *Fitter* (customers, fittings, videos, reports).
- **Users** (admin only): create, rename, change role, deactivate, reset password, delete.
  At least one active administrator always remains.
- **My account** (click your own name): change password – other devices are signed out.
- Sign-in stays valid for 30 days (`BIKEFIT_SESSION_DAYS`), handy for the iPad.
- After 5 failed attempts, sign-in is locked for 5 minutes.
- New fittings automatically get the signed-in user as fitter.

## Running in a container (Docker / Unraid)

The image contains everything incl. pose models (works offline). Data and configuration live in two volumes:

| Path in the container | Content | Suggestion for Unraid |
|---|---|---|
| `/data` | database and videos – **back up regularly** | `/mnt/user/appdata/bikefit/data` |
| `/config` | `settings.json`, `measurements.json`, `metrics.json`, `locales/`, `assets/` | `/mnt/user/appdata/bikefit/config` |

Missing config files are created with defaults at startup. Everything changed on the **Settings** page (logo, own CSS
files, SMARTfit fields, metrics, languages) is stored in `/config` as well.

| Environment variable | Default | Meaning |
|---|---|---|
| `PUID` / `PGID` | `99` / `100` | file permissions (Unraid: nobody/users) |
| `BIKEFIT_ADMIN_USER` / `BIKEFIT_ADMIN_PASSWORD` | `admin` / – | first administrator (very first start only) |
| `FORWARDED_ALLOW_IPS` | `*` | proxies whose `X-Forwarded-*` headers are trusted |
| `BIKEFIT_SESSION_DAYS` | `30` | validity of the sign-in |
| `TZ` | – | time zone, e.g. `Europe/Berlin` |

### Option A – ready-made image (recommended for Unraid)

The workflow `.github/workflows/docker.yml` builds `ghcr.io/jhbriese/bikefit-assistant:latest` on every push to
`main` and a fixed version (e.g. `:1.0.0`) for every tag `v*`.

1. Copy the file `unraid/bikefit.xml` to
   `/boot/config/plugins/dockerMan/templates-user/my-bikefit.xml`.
2. Unraid → *Docker → Add Container* → choose the template “bikefit”, set the admin password, *Apply*.

For your own fork, adjust the repository in the template. If the repository is private, set the package to “Public”
under *GitHub → Packages → Package settings* or store the registry login in Unraid.

### Option B – build directly on the Unraid server

Copy the project folder, e.g. to `/mnt/user/appdata/bikefit/src`, then in the Unraid terminal:

```bash
cd /mnt/user/appdata/bikefit/src
docker compose up -d --build      # or with the "Compose Manager" plugin
```

Set `BIKEFIT_ADMIN_PASSWORD` in `docker-compose.yml` first. Updates: copy the new code and repeat the command.

### Nginx Proxy Manager (SSL)

1. *Proxy Hosts → Add Proxy Host*: domain e.g. `bikefit.example.com`, scheme `http`,
   forward hostname/IP = IP of the Unraid server, forward port `8000`. Enable “Block Common Exploits”.
2. Tab *SSL*: request a Let's Encrypt certificate, enable “Force SSL” and “HTTP/2”.
3. Tab *Advanced* – important for large video uploads from the iPad:

   ```nginx
   client_max_body_size 2G;
   proxy_request_buffering off;
   proxy_read_timeout 600s;
   proxy_send_timeout 600s;
   ```

Notes:

- If NPM is in the same Docker network, the container name `bikefit` can be used instead of the IP.
- If port 8000 is only reachable in the LAN, `FORWARDED_ALLOW_IPS=*` can stay. Otherwise enter the IP of the NPM
  container (clients could otherwise fake their IP and bypass the lockout after failed attempts).
- The iPad can use either the domain (HTTPS) or `http://<unraid-ip>:8000` directly in the LAN.
  To use the domain in the LAN, point it to NPM in the router/DNS (e.g. Pi-hole, AdGuard) if necessary.
- The server does not answer requests from the internet unless NPM is exposed accordingly. If you only use the app
  in the shop, do not make it public (or restrict it to the LAN with an NPM access list).
- Display PC: the live connection uses server-sent events over normal HTTPS – “Websockets Support” is not needed.
  The server sends a sign of life every 15 s so that NPM does not close the connection.
- Performance: the analysis uses the CPU (about 2–4 cores). To limit it: Unraid → container → *CPU Pinning*.

#### Making only the consent page public

If customers are to open their consent links at home, the domain must be reachable from the internet. To allow only the
consent page from outside, add this in the *Advanced* tab (adapt the address range to your LAN):

```nginx
set $outside 1;
if ($remote_addr ~ "^192\.168\.") { set $outside 0; }
if ($uri ~ "^/(consent\.html$|js/|css/|assets/|custom/|api/consent(/pdf|/mail)?$|api/i18n/|api/auth/status$)") { set $outside 0; }
if ($outside) { return 403; }
```

Test it with a phone on mobile data: the consent link must open, the start page must be refused.

## Customising

Most customisation is done by admins directly in the app under **Settings**:

| Section | What |
|---|---|
| General | shop name, address & contact (header and report), data protection (address of the app for consent links, details in the consent form incl. external server operator), mail server, logo, edit or reset the CSS for theme (`theme.css`) and report (`report.css`) |
| Fitting | accuracy vs. speed of the analysis (model `lite`/`full`/`heavy`), groups and fields of the SMARTfit measurements, names and explanations of metrics, hide metrics, create, sort and delete **bike types** with their own target ranges (green/orange/red) and remarks |
| Displays | display PCs and their keys |
| Localisation | default language, edit all texts, add languages, import and export language packs |

Settings are stored in the config folder (`BIKEFIT_CONFIG_DIR`, locally `data/config/` by default, `/config` in the
container). The files in `config/` and `locales/` of the project are only the defaults.

For deeper changes to the code:

| What | Where |
|---|---|
| Layout of the interface | `frontend/css/app.css`, views in `frontend/js/views/` |
| Structure of the report | `frontend/js/views/report.js` |
| Supplied texts | `locales/en.po`, `locales/de.po` |
| Supplied logo & icons | templates in `branding/`, then `python scripts/make_icons.py` (creates `frontend/assets/`) |

### Languages

Everyone can choose their language under *My account* or on the sign-in page; otherwise the default language applies.

All texts live in gettext files (`.po`); the code only contains message keys such as `common.save`.

- `locales/<code>.po` – supplied packs. English is the reference: a text missing in another language is shown in English.
- `<config>/locales/<code>.po` – customised texts and added languages. Only deviations from the supplied packs are
  stored, so updates still deliver new and corrected texts.

**Adding a language:** *Settings → Localisation → Add language*, then translate in the app – or export the pack,
translate it with a program such as [Poedit](https://poedit.net) and import it again. Placeholders such as `{name}` must be
kept. To supply a language with the project, put the exported file into `locales/`.

The names of SMARTfit fields, metrics and bike types are part of the language packs, too (`config.*`). In
*Settings → Fitting* they are edited in the language you are currently using; translations are added under *Localisation*.

For developers: new texts need an entry in both `en.po` and `de.po`; the tests report missing and unused keys as well as
differing placeholders.

### Bike types & target ranges

Supplied are road (endurance), road (race), gravel, triathlon / time trial, mountain bike and trekking / city. The target
ranges depend on the bike type chosen in the fitting; the first bike type in the list is the default (e.g. for fittings
without a bike type). The starting values are partly backed by studies (knee angle, torso in time trials) and partly
common practitioner guide values – sources and classification are given in the remarks of each bike type. Adapt them to
your own fitting philosophy.

The remarks are one text per bike type, the same in all languages (supplied in English).

### Upgrading from 1.1

Remarks of bike types move from the language packs to `metrics.json` at the first start; customised remarks are kept (the
English one, if there are several). The database is rebuilt once to remove remains of data deleted earlier.

### Upgrading from 1.0

Names from `measurements.json` and `metrics.json` are moved to the language packs at the first start. The old files are
kept in `<config>/backup-v1/`; to return to version 1.0, copy them back first.

## Architecture

```
backend/app/            Python server (FastAPI)
  main.py               app, serves frontend/
  config.py             paths and JSON settings
  i18n.py               language packs, customised texts, import/export
  labels.py             names of fields, metrics and bike types in the current language
  migrations.py         upgrades of data from older versions
  db.py                 SQLite (data/bikefit.sqlite3)
  auth.py               users, passwords, sessions
  api/routes.py         REST API under /api
  api/auth_routes.py    sign-in and user management, texts of the interface
  api/admin_routes.py   settings (admins only)
  api/i18n_routes.py    localisation settings (admins only)
  api/privacy_routes.py consent, data export, data protection settings
  smartfit.py           reading SMARTfit fitting reports (PDF)
  report_pdf.py         final report as a PDF (iPad, e-mail)
  geometry.py           geometry drawing with the SMARTfit measuring points (SVG, PDF)
  privacy/              consent, permanent deletion, export, e-mail
  api/display_routes.py display PC: sign-in by key, live connection, control
  display.py            keys and distribution of the state to the displays
  worker.py             background analysis (queue)
  pose/                 pose detection (MediaPipe; replaceable via PoseEstimator)
  analysis/
    media.py            conversion to H.264 MP4 (ffmpeg is included)
    angles.py           smoothing, angles, pedal strokes, metrics
    rear.py             view from behind: pelvis and shoulders
    pipeline.py         steps per video, still images for the report
    corrections.py      manual corrections of the joint points
    render.py           overlay for report images
frontend/               web interface (HTML/CSS/JS without a build step)
  js/i18n.js            loads the language pack, t("key")
  js/editor.js          move points (mouse/finger, loupe)
  consent.html, js/consent.js   consent page for customers (personal link)
  js/cast.js            "Show on display" (control)
  display.html, js/display.js   view on the display PC
  manifest.webmanifest, sw.js   installation as an app
config/                 settings (JSON, defaults)
locales/                language packs (gettext .po)
Dockerfile, docker/     container image
docker-compose.yml      example for Docker Compose
unraid/bikefit.xml      Unraid template
data/                   database and videos (not in Git, back up regularly!)
tests/                  python -m unittest discover tests
```

For every video, `data/videos/<id>/` contains: original, `video.mp4` (browser version), `pose.json`
(joint points per frame), `analysis.json` (angles, pedal strokes, metrics), `thumb.jpg` and, if any,
`corrections.json` (manual corrections).

## Google Coral

The Coral accelerator is of little use for this application:

- The analysis runs on the PC after recording; MediaPipe manages about 15–40 frames/s on a normal CPU, so a
  15 s video at 60 fps is done in about 0.5–1 minute.
- The models available for Coral (MoveNet/PoseNet) detect only 17 points **without heel and toe** – the foot angle
  could not be measured, and accuracy is lower than with MediaPipe BlazePose.

Pose detection is replaceable via `backend/app/pose/base.py`; a Coral backend could be added if needed.

## Ideas for later versions

- Front view: knee tracking (knee axis above the foot)
- Marker detection (stickers on the joints) for even more accurate measurements
- Import of SMARTfit export files
- PDF creation on the server and sending by email

## License

Copyright © 2026 Jan-Hendrik Briese

The source code is licensed under the **GNU Affero General Public License v3.0** ([LICENSE](LICENSE)).
In short: you may use, modify and share the software freely – also in your own shop. If you make a modified version
available to others (even just as a web service over the network), you must publish its source code under the same license.

The name and logo “BikeFit Assist” are excluded, see [branding/README.md](branding/README.md).

Components used (own licenses): MediaPipe and pose models (Apache 2.0), FastAPI (MIT), OpenCV (Apache 2.0),
NumPy/SciPy (BSD), Pillow (MIT-CMU), polib (MIT), segno (BSD), fpdf2 (LGPL),
DejaVu fonts ([license](backend/app/fonts/LICENSE-DejaVu.txt)), FFmpeg via imageio-ffmpeg (LGPL/GPL).
