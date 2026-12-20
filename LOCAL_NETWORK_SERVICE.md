# Jellyfin Media Manager on the Local Network

This project can run as a single FastAPI service that also serves the built Vue frontend.

## Recommended shape

- Build the Vue app into `frontend/dist`.
- Run the FastAPI backend on `0.0.0.0:6601`.
- Let FastAPI serve both `/api/*` and the SPA routes.
- Keep the process alive with `systemd`.

## Why this works

The frontend already calls relative `/api/...` endpoints. Once FastAPI serves the built files, browser requests and API requests share the same origin, so no extra CORS setup or reverse proxy is required for LAN use.

## One-time setup

1. Create the backend environment file.

```bash
cd /home/yasha/PythonScripts/jellyfin-media-manager/backend
cp .env.example .env
```

2. Review these values in `backend/.env`.

```dotenv
PLAYBACK_REPORTING_DB_PATH=/var/lib/jellyfin/data/playback_reporting.db
JELLYFIN_METADATA_DB_PATH=/var/lib/jellyfin/data/jellyfin.db
JELLYFIN_ROOT_PATH=/var/lib/jellyfin/root/default
FFMPEG_PATH=/usr/lib/jellyfin-ffmpeg/ffmpeg
QSV_DEVICE_PATH=/dev/dri/renderD128
REENCODE_JOBS_DB_PATH=/home/yasha/PythonScripts/jellyfin-media-manager/backend/reencode_jobs.db
API_HOST=0.0.0.0
API_PORT=6601
FRONTEND_DIST_PATH=/home/yasha/PythonScripts/jellyfin-media-manager/frontend/dist
```

3. Build the frontend.

```bash
cd /home/yasha/PythonScripts/jellyfin-media-manager/frontend
npm ci
npm run build
```

4. Start the backend manually for a quick test.

```bash
cd /home/yasha/PythonScripts/jellyfin-media-manager/backend
python3 main.py
```

5. Open it from another device on the same LAN.

```text
http://SERVER_IP:6601/
```

To discover the server IP on the Jellyfin machine:

```bash
hostname -I
```

## Run it as a service

The repo includes a sample unit at `deploy/jellyfin-media-manager.service`.

Install it:

```bash
sudo cp /home/yasha/PythonScripts/jellyfin-media-manager/deploy/jellyfin-media-manager.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now jellyfin-media-manager
```

Inspect status and logs:

```bash
systemctl status jellyfin-media-manager
journalctl -u jellyfin-media-manager -f
```

## Firewall

If the server firewall is enabled, allow TCP `6601`.

Example with UFW:

```bash
sudo ufw allow 6601/tcp
```

## Development mode on the LAN

For development, the Vite server now accepts host and port overrides.

```bash
cd /home/yasha/PythonScripts/jellyfin-media-manager/frontend
VITE_HOST=0.0.0.0 VITE_PORT=5173 VITE_API_TARGET=http://SERVER_IP:6601 npm run dev
```

## Notes

- FastAPI can serve the built Vue frontend correctly for this use case.
- If you later want HTTPS, auth, or a friendlier hostname, put Caddy or Nginx in front of this service.
- Rebuild the frontend after UI changes with `npm run build`.
