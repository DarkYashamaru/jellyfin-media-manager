# Jellyfin Media Manager

Jellyfin Media Manager is a self-hosted web application for reviewing Jellyfin media libraries, identifying unwatched content that occupies significant disk space, and re-encoding selected titles to AV1.

It combines Jellyfin metadata, playback history, and filesystem information to help you make informed decisions about media storage. The application runs on a machine with access to the Jellyfin databases and media files.

## Features

- **Library dashboard** — discover Jellyfin libraries, their source directories, and missing media paths.
- **Storage analysis** — identify unplayed movies and TV shows, ranked by their disk usage.
- **Media inspection** — inspect video, audio, and subtitle streams and group files with similar stream layouts.
- **Re-encoding plans** — choose an AV1 profile and preview output paths, stream handling, and FFmpeg arguments for each file.
- **Background encoding** — process a selected title and monitor file-level progress, FFmpeg output, and job results from the browser.
- **Persistent job status** — store encoding jobs and results in a dedicated SQLite database.

## How it works

The Python backend reads Jellyfin's metadata and Playback Reporting databases in read-only mode. It resolves library source paths, calculates media sizes from the filesystem, and uses FFmpeg to inspect and encode video files. The Vue frontend communicates with the backend through a JSON API.

An unwatched title is one with no matching activity in the Playback Reporting database. For a TV show, recorded playback of any associated episode counts as activity for the show. Results therefore depend on the playback history available in that database.

Re-encoding writes new MKV files into a user-selected output directory. Original media remains available for review, and any subsequent replacement or cleanup is a manual operation.

## Requirements

- Python 3.11 or later, with `pip` and `venv`.
- Node.js `^22.18.0` or `>=24.12.0`, with npm.
- A Jellyfin installation with the Playback Reporting plugin and compatible SQLite databases.
- FFmpeg with an AV1 encoder, such as Jellyfin's bundled FFmpeg. Hardware acceleration also requires a compatible GPU, drivers, and access to its render device.
- Read access to the Jellyfin databases, library configuration directories, and media files.
- Write access to the encoding output directory, application job database, and log directory.

The example configuration assumes a Linux Jellyfin installation. Adjust the paths for your environment.

## Getting started

### 1. Set up the backend

From the repository root, create a virtual environment, install the Python dependencies, and create the local configuration file.

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

### 2. Configure the application

Edit `backend/.env` using the values in [backend/.env.example](backend/.env.example) as a starting point.

| Environment variable | Example value | Purpose |
| --- | --- | --- |
| `PLAYBACK_REPORTING_DB_PATH` | `/var/lib/jellyfin/data/playback_reporting.db` | Playback Reporting history database |
| `JELLYFIN_METADATA_DB_PATH` | `/var/lib/jellyfin/data/jellyfin.db` | Jellyfin metadata database |
| `JELLYFIN_ROOT_PATH` | `/var/lib/jellyfin/root/default` | Jellyfin library configuration root |
| `FFMPEG_PATH` | `/usr/lib/jellyfin-ffmpeg/ffmpeg` | FFmpeg executable |
| `QSV_DEVICE_PATH` | `/dev/dri/renderD128` | Hardware render device setting (see below) |
| `REENCODE_JOBS_DB_PATH` | `./reencode_jobs.db` | Application database for encoding jobs |
| `API_HOST` | `0.0.0.0` | Backend bind address |
| `API_PORT` | `6601` | Backend HTTP port |
| `FRONTEND_DIST_PATH` | `../frontend/dist` | Built frontend directory |

Relative paths in the example configuration assume that the backend is started from `backend/`.

The application configuration loads `QSV_DEVICE_PATH`. The encoder planner currently receives no device override and uses `/dev/dri/renderD128`.

Set `API_HOST=127.0.0.1` for local-only access, or use `0.0.0.0` to make the backend accessible on the local network.

### 3. Start the backend

From the repository root, in a terminal:

```bash
cd backend
source venv/bin/activate
python main.py
```

With the default port, the API is available at `http://localhost:6601`.

- Interactive API documentation: <http://localhost:6601/docs>
- Health endpoint: <http://localhost:6601/api/health>

### 4. Start the frontend in development mode

In another terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173> in your browser. Vite forwards `/api` requests to the backend at `http://127.0.0.1:6601` by default.

The development server accepts these environment overrides.

| Environment variable | Default |
| --- | --- |
| `VITE_HOST` | `0.0.0.0` |
| `VITE_PORT` | `5173` |
| `VITE_API_TARGET` | `http://127.0.0.1:6601` |

## Using the application

### Analyze media storage

1. Open **Analysis** from the sidebar.
2. Select a movie or TV library.
3. Review titles with no recorded playback, sorted from largest to smallest.
4. Use the displayed sizes and paths to decide which titles merit further review.

### Re-encode media

1. Open **Re-Encode** and select a library.
2. Browse unwatched or all titles, ordered by disk size.
3. Select a title to inspect its video files and stream layouts.
4. Enter an output directory on the backend machine and choose an encoding profile.
5. Review the generated encoding plan, including the selected encoder and output paths.
6. Start the background job and monitor its progress on the status page.

The current inspection workflow discovers video files recursively within title directories. The backend processes one encoding job at a time and preserves relative subdirectories in the output layout shown below.

```text
<output root>/<library>/<title>/<relative directory>/<filename>.av1-<height>p.mkv
```

Existing nonempty output files are skipped when a job runs. If the backend restarts during a job, its persisted status becomes `interrupted`. Check incomplete output files before starting the job again.

### Encoding profiles

The bundled profiles are defined in [backend/ffmpeg_tools/profiles.json](backend/ffmpeg_tools/profiles.json).

| Profile | Target height | Quality setting (CRF) | Opus audio bitrate |
| --- | ---: | ---: | ---: |
| `av1_720p_standard` | 720p | 25 | 128k |
| `av1_1080p_standard` | 1080p | 28 | 160k |
| `av1_legacy` | 480p | 24 | 128k |

These profiles encode video to AV1, copy compressed audio, convert recognized raw or lossless audio codecs to Opus, and retain subtitle streams. The encoder planner prefers supported hardware encoders (Intel QSV or VA-API) and can select software encoders such as SVT-AV1, rav1e, or libaom when available in FFmpeg. Actual hardware encoding depends on the installed device and drivers.

## Running as a standalone service

For regular use, FastAPI can serve the compiled frontend and the API from the same origin. Build the frontend from the repository root:

```bash
cd frontend
npm ci
npm run build
```

Then start the backend using the instructions above and visit <http://localhost:6601>. For access from another device, configure the backend to listen on `0.0.0.0` and open `http://SERVER_IP:6601`.

The application currently exposes its API without built-in authentication. Run it on a trusted network or behind an authenticated reverse proxy.

See [LOCAL_NETWORK_SERVICE.md](LOCAL_NETWORK_SERVICE.md) for LAN configuration, firewall settings, and systemd installation instructions. A sample systemd unit is available at [deploy/jellyfin-media-manager.service](deploy/jellyfin-media-manager.service). Adjust its user and absolute paths to your installation before using it.

## Technology stack

- **Backend:** Python, FastAPI, Uvicorn, SQLite, python-dotenv and FFmpeg.
- **Frontend:** Vue 3, TypeScript, Vue Router, Pinia and Vite.
- **Development tools:** Vitest, vue-tsc, ESLint, Oxlint and Prettier.

## Project structure

```text
jellyfin-media-manager/
├── backend/
│   ├── analysis/          # Playback history and storage analysis
│   ├── config/            # Environment-backed application settings
│   ├── database/          # Playback Reporting database access
│   ├── ffmpeg_tools/      # Media probing, profiles, planning and execution
│   ├── filesystem/        # Media path and size utilities
│   ├── jellyfin/          # Library discovery and metadata access
│   ├── reencode/          # Encoding workflow, background jobs and persistence
│   ├── utils/             # Application logging
│   ├── main.py            # FastAPI entry point
│   └── requirements.txt   # Python dependencies
├── frontend/              # Vue application
│   └── src/               # Views, routing, components and tests
├── deploy/                # Example systemd service
├── logs/                  # Rotating application logs
└── LOCAL_NETWORK_SERVICE.md
```

## Development checks

From `frontend/`, run the frontend unit tests and type checker:

```bash
npm run test:unit -- --run
npm run type-check
```

The frontend also provides `npm run lint` and `npm run format` for linting and formatting source files.

For backend troubleshooting, consult `logs/jellyfin-media-manager.log` and the terminal output. Encoding job records and per-file results are stored in the database configured by `REENCODE_JOBS_DB_PATH`.
