# Learning System

**A local-first learning and teaching system: one knowledge base, one mastery model, two perspectives — learner and teacher. The Teaching Center connects a local question bank, reference library, knowledge base and teaching archive with score tracking, printable wrong-question sheets and personalized one-paper-per-student generation; the Growth RPG turns the same data into a class character compendium.**

Same subject pack, two views. In the **Learner** view you see where you stand on each knowledge point and what to practice next; in the **Teacher** view you see the class distribution, who is weak, and generate a printable paper in one click. The **Teaching Center** page (`/teaching.html`) adds the four local teaching libraries, exam scores, wrong-question retry sheets and personalized paper generation. The **Growth RPG** page (`/rpg.html`) turns the same data into a class character compendium with levels, XP bars, skill trees and dungeon progress. No accounts required on localhost, no cloud, no internet, zero third-party dependencies — `python server.py` is enough.

> Current version **v0.5.0** (2027-01-01): adds the **Growth RPG · Class Character Compendium** (`/rpg.html`) — reads the same four teaching libraries, personalized-question data and latest stage-exam battle report to render student levels / XP bars / five-dimension classes / knowledge skill trees / dungeon unlock chains / class mastery overview, and excludes statistical report files from the question-pool selection. All v0.4 **Teaching Center** features (`/teaching.html`: four libraries, score system, printable wrong-question sheet, personalized paper generation) and v0.3.1 security, packaging, Docker and CI features remain.

## Quick start

Requirements: Python 3.10+ (standard library only).

```bash
python server.py
# open http://127.0.0.1:8787
```

- First run creates the database and writes demo data (2 sample packs, 2 demo classes with 24 fictional students, a few sample attempts).
- Start empty: `python server.py --no-seed --db /path/to/empty.db`
- Delete `data/growth.db` (plus `-wal` / `-shm`) to reset local data.
- Options: `--port 9000`, `--data-dir /path`, `--db /path/growth.db`.

### LAN / remote access (password required)

```bash
export LEARNING_SYSTEM_PASSWORD='at-least-8-chars'
python server.py --host 0.0.0.0 --port 8787
```

Binding to a non-loopback address **requires** an access password. Login uses an HttpOnly, SameSite=Strict session cookie (24 h, in-memory); all POSTs require a CSRF token + same-host Origin. Only use `--allow-anonymous` on a fully trusted LAN — never expose it directly to the public internet. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Docker, HTTPS reverse proxy (Caddy/Nginx), systemd, backup and restore.

### Install as a command

```bash
pip install .
learning-system            # same as python server.py
```

### Docker

```bash
docker build -t learning-system .
docker run -d --name learning-system -p 127.0.0.1:8787:8787 \
  -e LEARNING_SYSTEM_PASSWORD='change-me-please' \
  -v learning-system-data:/data learning-system
```

## Features

| Module | What it does |
| --- | --- |
| **Item-by-item practice** | Answer feedback shows correctness, XP and KP status only; answers & explanations are revealed at the end of the set |
| **Question types** | `single`, `multi` (all-or-nothing), `judge` (auto options 正确/错误), with `tier` difficulty |
| **XP & levels** | +10 correct, +1 wrong, never decreases; Lv.0–Lv.9 titles with a clickable ladder |
| **Lecture notes** | Per-KP mnemonic / key points / pitfalls / long explanation; weak KPs unlock a printable personal lecture with wrong-question review |
| **Recite mode** | Flashcard-style answer browsing; does not record attempts or affect mastery/XP |
| **Knowledge star map** | Topological SVG of prerequisites colored by mastery status |
| **Wrong book + favorites** | Wrong answers auto-collected; star any question; correctly re-answered items leave the wrong book but keep the star |
| **Stats** | 14-day answer trend, accuracy, active days, mastery distribution, recent mistakes |
| **Backup / restore** | Export the current pack's attempts + favorites as JSON; import replaces them (validated, transactional) |
| **Class & roster** | Create classes bound to a pack; paste a roster (`01 张三` or plain names); duplicate names skipped |
| **Papers & CSV** | Generate papers by KP, keep paper history, preview/print, export class CSV |
| **Teaching Center** | Four local teaching libraries (read-only browser), score tracking, printable wrong-question sheets, personalized paper generation, reviewed exam archive |\n| **Growth RPG** | Class character compendium: levels / XP, five-dimension classes, knowledge skill tree, dungeon progress, class mastery overview, data-source health check |\n| **Security & data** | Optional password gate, CSRF/Origin checks, CSP and security headers, 4 MB body limit, path traversal protection, schema migrations + WAL |

## Screenshots

The UI uses the "kaleidoscope" design system: LXGW WenKai GB local font, asymmetric hero banners, 14-step neutral scale, 8 hues × 10 shades, metallic gradients. Screenshots live in `docs/screenshots/` (from v0.2; the core layout is unchanged in v0.3).

## Data & privacy

- Everything is stored locally in `data/growth.db` (SQLite). Nothing is uploaded anywhere.
- Demo students/names/scores are generated fictional data.
- Real rosters and scores are personal data (often of minors): **never commit them to a public repo**, and do not expose the service to the internet without HTTPS + a strong password.
- `data/` is git-ignored. Use JSON export/import for per-pack backups, or stop the service and copy the database (WAL mode: use `sqlite3 .backup` while running).

## Repository layout

```text
server.py              # stdlib HTTP server, auth/CSRF/security headers, API + static
engine/                # paths, packs, mastery, growth, db (migrations), seed, service, teaching, rpg
web/                   # plain HTML/CSS/JS front-end (no build step, strict CSP)
packs/                 # demo-math, demo-english, _template
tests/                 # unittest suite (mastery, service, v0.2, v0.3, teaching, rpg, HTTP) + e2e CDP script
docs/                  # DATA_FORMAT, MASTERY_RULES, DEPLOYMENT, FAQ, screenshots
.github/               # CI workflow (3.10–3.13 + Docker smoke), issue/PR templates
pyproject.toml / setup.py
Dockerfile / .dockerignore
start.sh / 启动.bat
```

## Docs

- [docs/DATA_FORMAT.md](docs/DATA_FORMAT.md) — subject pack format
- [docs/MASTERY_RULES.md](docs/MASTERY_RULES.md) — mastery, XP, study/test separation rules
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — local, LAN, Docker, HTTPS reverse proxy, systemd, backups
- [docs/FAQ.md](docs/FAQ.md) — common questions
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [CHANGELOG.md](CHANGELOG.md)

## Tests

```bash
python -m unittest discover -s tests -v
```

55 tests: mastery rules (7), base service (7), v0.2 features (12), v0.3 schema/backup (7), HTTP routes & auth (8), Teaching Center (7), Growth RPG (7). Browser smoke test (needs Node 22+ and Chrome):

```bash
GE_URL=http://127.0.0.1:8790 node tests/e2e/cdp_smoke.mjs
```

## Roadmap

- [ ] CSV / Excel import for knowledge points and questions
- [ ] Student accounts & multi-tenant isolation (teacher sees class, students see themselves)
- [ ] Fill-in-the-blank and open-ended question types
- [ ] PWA / offline, accessibility polish, i18n
- [ ] Release workflow / published container image

## License

MIT — see [LICENSE](LICENSE). The bundled LXGW WenKai GB font subset in `web/fonts/` is licensed under [SIL Open Font License 1.1](web/fonts/OFL.txt).
