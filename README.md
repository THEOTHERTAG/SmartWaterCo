# DripHub · Water leak monitor

Interactive dashboard for an Arduino-based water leak monitor.  
Made by **Jitamitra Das** & **Sai Swaroop Padhi**.

- Live flow gauge, schematic, event history, demo mode  
- **USB** connection via Web Serial (Chrome / Edge)  
- Optional **WhatsApp alerts** via a small local `Backend.py` (FastAPI)  
- Themes, cookie notice, and mobile-friendly UI  

This repo is ready for **GitHub → Cloudflare Pages** (free static hosting).

---

## Deploy on Cloudflare Pages (free)

1. Push this folder to a GitHub repository.
2. In [Cloudflare Pages](https://pages.cloudflare.com/):
   - **Create project** → Connect to Git → select the repo  
   - Build settings:  
     - Framework preset: **None**  
     - Build command: *(leave empty)*  
     - Build output directory: `/` (or leave default)  
   - Deploy
3. Your site will be live on `https://<project>.pages.dev`.

No build step is required — `index.html` is the whole front-end.

---

## USB (Arduino) connectivity

Works in **Chrome** or **Edge** on desktop (and many Chromebooks):

1. Open the site (or `index.html` locally).
2. Click **Connect Arduino**.
3. Choose the serial port for your Uno / compatible board.
4. The sketch must print one status line per second (same format the original project uses).

**If connect fails:**

- Close **Serial Monitor** or **Serial Plotter** in Arduino IDE (they lock the port).
- Or fully quit Arduino IDE, then try again.
- Only one program can own the COM/tty port at a time.

Web Serial requires a secure context (`https://` or `http://localhost`). Cloudflare Pages provides HTTPS, so USB works there after you grant permission.

---

## Backend.py (WhatsApp alerts)

Alerts are optional. The page talks to a local (or remote HTTPS) API:

| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Is Backend.py running? Twilio configured? |
| `POST /api/test-whatsapp` | Send a test message |
| `POST /api/telemetry` | Live readings / leak events |
| `POST /api/alert-now` | Force an alert |

Default address in the UI: `http://localhost:8000`.

### Run the backend on your computer

```bash
pip install fastapi uvicorn httpx python-dotenv
# put Twilio credentials in a .env next to Backend.py
python Backend.py
```

Then in the app: **Setup → WhatsApp** → tick **Send alerts** → **Check** / **Send test**.

**Note:** From the Cloudflare HTTPS site, browsers block plain `http://` backends (mixed content) except `localhost` in some cases. For a public backend, use HTTPS. For local use, open the page as a local file or via `http://localhost` while Backend.py runs.

The UI already polls `/health` and shows **Backend not reachable** when `Backend.py` is stopped.

---

## Cookie notice

A small banner explains that DripHub only uses **localStorage** (theme, progress, WhatsApp settings, consent). No third-party tracking cookies. Choice is stored as `dh_cookie_consent`.

---

## Local preview

Open `index.html` in Chrome/Edge, or serve the folder:

```bash
npx --yes serve .
# or: python -m http.server 8080
```

---

## Project layout

```
driphub/
├── index.html      # Full app (UI + Web Serial + WhatsApp client)
├── Backend.py      # Optional FastAPI backend for WhatsApp
├── .gitignore
└── README.md
```

---

## Licence

Use freely for school / exhibition projects. Credit the authors when you share the project.
