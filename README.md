# Learning Recsys Lab

An educational platform for exploring recommendation systems through courses, learning resources, video progress, personalized recommendations, and an interactive algorithms lab.

This repository extends an existing React and FastAPI application. It keeps the PostgreSQL and MinIO architecture, Alembic migrations, private media storage, and existing learner and administrator workflows.

## Run with Docker Compose

Requirements: Docker Engine with the Compose plugin, and network access to download container images and build dependencies on the first run.

From the repository root:

```sh
# Create this only if you do not already have a local .env file.
test -f .env || cp .env.example .env
```

Set private values for `POSTGRES_PASSWORD`, `ADMIN_PASSWORD`, and `S3_SECRET_KEY` in `.env` before sharing the environment. Keep `.env` local and do not commit it.

Start the services:

```sh
docker compose up --build
```

Open [http://localhost:8013](http://localhost:8013). The web port can be changed with `WEB_PORT` in `.env`. Sign in as the administrator configured by `ADMIN_EMAIL` and `ADMIN_PASSWORD`. A learner account is created from `DEMO_EMAIL` and `DEMO_PASSWORD` when those values are set; administrators can also create learner accounts in the Administration panel.

To stop the services, press `Ctrl+C`. To start them in the background, use `docker compose up --build -d`; then use `docker compose logs -f` to inspect logs and `docker compose down` to stop the services. **Do not use `docker compose down -v`** unless you intend to delete the PostgreSQL, MinIO, and model-cache volumes.

The first build may take a while. The API image includes CPU PyTorch and Sentence Transformers by default. To omit those optional semantic dependencies on a machine with limited disk or memory, set `INSTALL_SEMANTIC=false` in `.env` and rebuild. Embedding-based algorithms will then be unavailable. Preparing the semantic model in Administration requires a separate model download.

## What works today

### Learner experience

- Sign in, edit declared interests, search and filter the available resource catalogue.
- Receive course-resource recommendations from the actual backend recommendation service.
- Open video and PDF resources, resume video playback, track viewed coverage, and save favorites or useful/not-yet feedback.
- Explore 14 curriculum chapters and 42 lesson outlines covering foundations through production. Lesson descriptions include objectives, exercises, and suggested readings; video entries are clearly marked as educator placeholders.
- Browse the Algorithms Lab to see registered methods and run a selected recommender against the current catalogue.

The curriculum outlines currently live in frontend code. They are not yet database-backed lessons, and lesson-by-lesson completion is not tracked.

### Algorithms currently registered

- **Content and baseline:** popularity, legacy lexical similarity, TF-IDF, and a second TF-IDF demonstrator variant.
- **Diversification and semantic content:** TF-IDF + MMR, Sentence Transformers embeddings, embeddings + MMR, and TF-IDF/embedding fusion + MMR.
- **Collaborative:** user-based CF, item-based CF, truncated SVD, and BPR.

Collaborative methods use substantial playback events and positive feedback, not pauses or seeks. New users and sparse histories fall back to popularity. SVD and BPR are bounded educational implementations that train synchronously on the pilot data; an offline training and model-publication workflow is still needed for production-scale use. Embedding-based methods require an administrator to prepare the configured model before they become available.

Neural Collaborative Filtering, Two-Tower, sequential, graph/LightGCN, bandit, and context-aware recommenders are **not implemented**. The registry’s filtering/rules and collaborative hybrid families also remain incomplete. The curriculum discusses these topics, but the app does not claim they are working algorithms.

### Administration

- Create and edit courses and resources, archive content, and create learner accounts.
- Upload MP4 and PDF files to private MinIO storage. Access is authorized by the API using temporary signed URLs.
- Inspect recommendation algorithm details and sources, preview methods, and prepare the semantic model.
- View interaction analytics, manage retention settings, and export pseudonymized data.

## Local development without Docker

The backend can use SQLite for local development. Private uploads require a compatible S3/MinIO service and the storage settings in `.env.example`.

Backend (Python 3.12):

```sh
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
export DEMO_EMAIL=learner@example.com
export DEMO_PASSWORD='choose-a-long-local-password'
export ADMIN_EMAIL=admin@example.com
export ADMIN_PASSWORD='choose-another-long-password'
uvicorn app.main:app --reload --host 127.0.0.1
```

In a second terminal, install and start the frontend (Node.js 22+):

```sh
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite, usually [http://localhost:5173](http://localhost:5173). Vite proxies `/api` requests to the backend on port 8000. The API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs). In the Compose setup, use [http://localhost:8013/api/docs](http://localhost:8013/api/docs).

## Tests and build

Backend:

```sh
cd backend
python -m pytest -q
```

Frontend:

```sh
cd frontend
npm test
npm run build
```

## Architecture

| Area | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite |
| API | Python, FastAPI, SQLAlchemy |
| Database | PostgreSQL in Compose; SQLite for local development |
| Migrations | Alembic, run by the API on startup |
| Private media | MinIO, accessed through temporary signed URLs |
| Recommendation | Modular Python algorithms using scikit-learn, NumPy, and SciPy |
| Runtime | Docker Compose |

Useful project locations:

```text
backend/app/                 FastAPI application and database models
backend/app/recommenders/    Recommendation interface, registry, and algorithms
backend/app/data/            Seed catalogue data
backend/tests/               Backend tests
frontend/src/                Learner UI, administrator UI, player, and curriculum
frontend/tests/              Frontend tests
docs/                        Development, events, analytics, algorithm, and curriculum guides
compose.yaml                 PostgreSQL, API, MinIO, and web services
```

## Documentation

- [Development and local setup](docs/DEVELOPMENT.md)
- [Recommendation algorithms](docs/ALGORITHMS.md)
- [Curriculum scope and current limitations](docs/CURRICULUM.md)
- [Video event contract](docs/EVENTS.md)
- [Analytics and data handling](docs/ANALYTICS.md)
- [Upgrade notes](docs/UPGRADE.md)
- [Project backlog](docs/BACKLOG.md)

## Pilot limitations

This is an educational pilot, not a production deployment recipe. The app does not yet provide persistent lesson management/progress, catalog pagination, an offline model-training pipeline, or all advanced algorithm families in the curriculum. Review authentication, HTTPS, secrets, media uploads, data-retention policy, backups, and access controls before exposing it beyond a trusted local environment.
