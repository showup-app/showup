# ShowUp
<img src="frontend/assets/icon.png" alt="ShowUp Logo" width="300">
Drop-in sports games with a show-up reputation. Hosts post a game, players join, attendance builds trust.

COMP 7082 Software Engineering, BCIT, Fall 2026. Group 15.

Team Members:
- Andrew - https://github.com/NamAnhLeGH
- Nikola - https://github.com/nvelinov1
- Raajvir - https://github.com/raajvir7
- Sara - https://github.com/sarawasim

## Overview
ShowUp is a drop-in sports events app that promotes reliable players and games. With ShowUp, game hosts can be assured that players who sign up for their games will actually show up. The app also resolves the issue of new players having trouble finding games to join. Since pick-up sports games are commonly shared privately within existing groups, it becomes harder for new players to find games. ShowUp provides one centralized location for hosts looking for reliable players to post their games, and for new players to find reliable games. ShowUp promotes reliable players thorough a user-based reputation score. New users start with the maximum reputation (100/100), so that they are given the opportunity to join any game. After the game, hosts mark the attendance of all the players who signed up. Showing up increases the player's reputation, while not showing up decreases it. Hosts can set a minimum reputation requirement for their games, ensuring that only reliable players sign up.

## Features
Some key features that ShowUp provides includes:
- **Game Hosting**: Users wanting to host a game can set all the details of the game according to their needs such as sport, location, date/time, cost, and minimum player reputation
- **Game Discovery**: Players can access a feed of open games and filter them by location and sport, so they can find the perfect game to join that fits their needs
- **Attendance Marks**: Hosts can mark the attendance for all the players after the game ends, to ensure that only reliable players attend
- **User Game History**: Users can see a history of their past hosted and joined games with reputation score updates  

## Layout

| Folder | What | Stack |
|---|---|---|
| `backend/` | REST API | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Postgres |
| `frontend/` | Mobile app | React Native (Expo), TypeScript |
| `landing/` | Landing page | React, Vite, TypeScript |
| `docs/` | ERD and decision records | Markdown |
| `docker/` | Local Postgres init scripts | SQL |
| `.github/workflows/` | CI for the backend and the frontend | GitHub Actions |

## Live

| What | Where |
|---|---|
| API | https://showup-api-d572.onrender.com |
| API docs (Swagger UI) | https://showup-api-d572.onrender.com/docs |
| Landing Page | https://showup-landing.onrender.com/ |

The API is on a free plan and sleeps after 15 idle minutes, so the first request can take about a
minute.

## Quick start (backend)

Needs [uv](https://docs.astral.sh/uv/) and Docker Desktop.

```bash
docker compose up -d db
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run fastapi dev app/main.py
```

API docs: http://localhost:8000/docs. Health: http://localhost:8000/health.

Full backend guide, with the environment variables, the endpoints, a flow to try and the known
limitations: [backend/README.md](backend/README.md).

## Quick start (frontend)

Needs Node.js (Version 22+ or 24+) and the backend running (or the live API).

```bash
cd frontend
npm install
cp .env.example .env
npx expo start
```

Full frontend guide: [frontend/README.md](frontend/README.md).

## Quick start (landing page)

Needs Node.js. No ``.env`` files required.

```bash
cd landing
npm install
npm run dev
```

Full landing page guide: [landing/README.md](landing/README.md).


## Tests

| Part | Command | What it runs |
|---|---|---|
| Backend | `cd backend && uv run pytest` | 162 tests: API tests against a real Postgres, plus unit tests of the reputation rules |
| Frontend | `cd frontend && npm test` | 71 tests in 15 files. Includes functional tests for the screens and the game and player cards and unit tests for the helper functions. Code coverage is >98% for all tested files |

Details: [backend/README.md](backend/README.md#tests) and [frontend/README.md](frontend/README.md#unit-and-functional-tests).

## CI/CD

| Stage | Backend | Frontend |
|---|---|---|
| Build | `uv sync --locked` | `npm ci` |
| Test | ruff, mypy, migrations on an empty Postgres, pytest | ESLint, Prettier, `tsc`, Jest |
| Deploy | Render builds the Docker image and deploys every commit on `main` | no deploy step in this repo |

- Both workflows run on every pull request and on every push to `main`
  ([backend.yml](.github/workflows/backend.yml), [frontend.yml](.github/workflows/frontend.yml)).
- `main` is protected: a change needs a pull request, one approval and a green backend check, and
  it is squash-merged.
- More in [backend/README.md](backend/README.md#cicd) and [frontend/README.md](frontend/README.md#continuous-integration).

## Decisions

- [docs/decisions/0001-backend-stack.md](docs/decisions/0001-backend-stack.md)
- [docs/decisions/0002-reputation.md](docs/decisions/0002-reputation.md)
- [docs/decisions/0003-following.md](docs/decisions/0003-following.md)
- Data model: [docs/erd.md](docs/erd.md)

## Board

Trello: https://trello.com/b/0RpZh6q1/showup
