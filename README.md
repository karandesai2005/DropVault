# DropVault

A minimal Dropbox-style file-sharing web app built for a **security reachability** blog post / demo.

DropVault deliberately pins known-vulnerable (or historically interesting) dependencies at specific **reachability tiers**, so scanners and runtime observers can be compared against ground truth.

> **Warning:** This application is intentionally insecure in places. Do not expose it to untrusted networks or production traffic. It exists for controlled security research and education.

## Features

1. **Signup / login** — session tokens issued and verified with **PyJWT**
2. **File upload** — stores files under a local `./uploads` (or `$DROPVAULT_DATA/uploads`) directory
3. **Fetch from URL** — code present using **urllib3** (see reachability tiers — not wired to any route/UI)
4. **Thumbnails** — image thumbnails via **Pillow**, only on an admin route
5. **Share as zip** — multi-file zip bundles via Python `zipfile`, downloadable by public share link
6. **Import shared bundle** — extract uploaded `.zip` / `.whl` archives with **wheel**'s `unpack()` into a per-user workspace

## Stack

- Python 3.9+
- FastAPI + Uvicorn
- SQLite via SQLAlchemy
- Jinja2 server-rendered HTML (no frontend framework)

## Pinned vulnerable / demo dependencies

| Package   | Version | Role in app |
|-----------|---------|-------------|
| PyJWT     | 2.3.0   | Session token encode/decode (every auth’d request) |
| Pillow    | 8.3.0   | Thumbnail generation (**admin route only**) |
| wheel     | 0.37.1  | Archive unpack for “import bundle” |
| urllib3   | 1.26.4  | Imported at startup for dead fetch-from-URL helper |
| requests  | 2.25.1  | **Declared only** — installed, never imported |

These versions are pinned in `requirements.txt`. Do **not** upgrade them for this demo.

## Reachability tiers

| Tier | Package | How the app is structured |
|------|---------|---------------------------|
| **Runtime confirmed** | PyJWT | `verify_token()` → `jwt.decode` on **every** authenticated request via `get_current_user`. |
| **Static reachable, NOT runtime triggered** | Pillow | `Image.open` only from `POST /admin/regenerate-thumbnails`. (Module may load at process start because the admin router is registered.) |
| **Static reachable, exploit-verified via PoC** | wheel | `POST /import-bundle` calls `wheel.cli.unpack.unpack()` with **no** member-name sanitization. |
| **Imported but dormant** | urllib3 | Top-level `import urllib3` + `PoolManager()` in `app/services/fetch_url.py`, pulled in from `app/main.py`. `download_from_url()` is **never** called (no route/UI). |
| **Not reachable (declared-only)** | requests | Pinned in `requirements.txt` and installed in the image, but **`import requests` appears nowhere** in the codebase — not at startup, not in routes, not in services. See `app/services/declared_only.py` (docstring-only marker; does not import `requests`). |

Logging is intentionally verbose (`stdout`) so you can confirm which paths fired under runtime observation.

## Quick start (local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open http://127.0.0.1:8000/login

### Demo accounts (from seed)

| Username | Password   | Role  |
|----------|------------|-------|
| alice    | alicepass  | user  |
| bob      | bobpass    | user  |
| admin    | adminpass  | admin |

## Docker

```bash
docker build -t dropvault:latest .
docker run --rm -p 8000:8000 -v dropvault-data:/data dropvault:latest
```

Health check: `GET /health` → `{"status":"ok","service":"dropvault"}`

## Kubernetes sketch

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: dropvault
spec:
  replicas: 1
  selector:
    matchLabels:
      app: dropvault
  template:
    metadata:
      labels:
        app: dropvault
    spec:
      containers:
        - name: dropvault
          image: dropvault:latest
          ports:
            - containerPort: 8000
          env:
            - name: DROPVAULT_SECRET
              valueFrom:
                secretKeyRef:
                  name: dropvault-secret
                  key: secret
            - name: DROPVAULT_DATA
              value: /data
            - name: DATABASE_URL
              value: sqlite:////data/dropvault.db
          volumeMounts:
            - name: data
              mountPath: /data
          readinessProbe:
            httpGet:
              path: /health
              port: 8000
          livenessProbe:
            httpGet:
              path: /health
              port: 8000
      volumes:
        - name: data
          persistentVolumeClaim:
            claimName: dropvault-pvc
---
apiVersion: v1
kind: Service
metadata:
  name: dropvault
spec:
  selector:
    app: dropvault
  ports:
    - port: 80
      targetPort: 8000
```

## Project layout

```
.
├── app/
│   ├── main.py              # FastAPI app, request logging middleware
│   ├── auth.py              # PyJWT sessions (runtime-confirmed)
│   ├── database.py
│   ├── models/
│   ├── routes/
│   │   ├── auth_routes.py
│   │   ├── files_routes.py  # upload, share zip, import bundle
│   │   ├── admin_routes.py  # Pillow thumbnails only
│   │   └── health.py
│   ├── services/
│   │   ├── storage.py
│   │   ├── thumbnails.py    # Pillow (admin-only call path)
│   │   ├── fetch_url.py     # urllib3 (dead code)
│   │   ├── zip_share.py
│   │   └── import_bundle.py # wheel.unpack (path traversal demo)
│   └── templates/
├── seed.py
├── requirements.txt
├── Dockerfile
├── entrypoint.sh
└── README.md
```

## API / page map

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| GET | `/health` | no | Liveness/readiness |
| GET/POST | `/login`, `/signup` | no | Session cookie `session_token` |
| GET | `/dashboard` | yes | File list + forms |
| POST | `/upload` | yes | Store file (no Pillow) |
| GET | `/files/{id}/download` | yes | Download |
| POST | `/share` | yes | Build zip share |
| GET | `/s/{token}` | no | Public zip download |
| POST | `/import-bundle` | yes | wheel unpack into workspace |
| POST | `/admin/regenerate-thumbnails` | admin | Pillow only call site |
| — | *(no route)* | — | `fetch_url.download_from_url` never registered |

## Security research notes

This repo is designed so that:

- **Runtime** agents see PyJWT on nearly every page load after login.
- **Static** analysis sees Pillow and wheel call graphs; only wheel is exercised by a normal (or adversarial) user action without admin privileges.
- **urllib3** appears in `requirements.txt` and source imports, but has zero runtime callers from the HTTP surface.

Do not add rate limiting, filename sanitization on import, or JWT algorithm lockdowns if you need the demo paths to remain as documented.
