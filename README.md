# Watchpost

**Live demo:** https://watchpost-demo.vercel.app

A practice project: security alerts for a made-up retailer, Northlane. Other systems send events, such as sign-ins and
network connections. Watchpost checks them against rules, groups them into alerts, writes a first draft of what happened,
and gives analysts a place to decide. All the data is invented, and no real company's systems or data are involved.

## Start

You need Docker.

    docker compose up --build --wait

Open http://localhost:3700 and sign in with the password `practice-only`:

| Email | Role |
| --- | --- |
| `ana@northlane.test` | Team lead. Can start practice attacks, and close anyone's alert |
| `ben@northlane.test`, `cho@northlane.test` | Analysts |

As Ana, choose a practice attack and press Start. The alert appears within about three seconds.
`docker compose down` stops everything and keeps the data. Add `-v` to delete it.

## How it works

    other systems -> ingest -> Kafka: events -> detector -> PostgreSQL: alerts, outbox
                                                   |                          |
                                             MongoDB: events                relay
                                                                              |
    browser -> web (nginx) -> console API            triage <- Kafka: alerts <-+

| Part | Job | Code |
| --- | --- | --- |
| ingest | Checks events and puts them in Kafka. Answers only when Kafka has them | `services/watchpost/ingest.py` |
| detector | Saves events, applies the rules, opens alerts | `detector.py`, `rules.py` |
| relay | Moves announcements from PostgreSQL to Kafka | `relay.py` |
| triage | Writes a first draft, with Claude or with fixed text | `triage.py`, `ai.py` |
| console | The API for the web pages | `console.py`, `alerts.py`, `auth.py`, `pipeline.py` |
| web | React pages, and a small component library with Storybook | `web/src`, `web/src/ui` |

The choices that matter most:

- **Nothing is lost, and nothing counts twice.** Kafka delivers at least once, so every handler can run twice safely.
- **An alert and its announcement are one transaction.** The outbox table makes that possible.
- **A bad message steps aside. A broken database stops the worker.** Mixing up the two either blocks the queue or loses data.
- **Closing needs the version you saw.** If an alert became worse meanwhile, the analyst must look again.
- **The model can suggest, and never act.** Its evidence must exist, its steps come from our list, and names are replaced
  before anything is sent.

## Development

    ./dev.sh                                   # everything from source, at http://localhost:3701
    cd services && uv run pytest               # needs: docker compose up -d --wait kafka postgres mongo
    cd web && npm install && npm test          # pages and components, with accessibility checks
    cd web && npm run storybook                # the component library, at http://localhost:6006
    python3 scripts/smoke.py                   # uses the running system from outside
    docker compose exec postgres psql -U postgres watchpost

Bad messages wait in the `dead` topic. After a fix: `cd services && uv run python -m watchpost.replay` (`--list` only looks).

### The live demo

    cd web && npm run build:demo               # the result is web/dist, a page that needs no server

It runs the real rules, practice attacks and draft texts as Python in the visitor's browser (Pyodide). `demo.py` keeps in memory
what Kafka, PostgreSQL and MongoDB do in the full system, and `tests/test_demo.py` sends both the same events and requests and
compares the answers. Publish `web/dist` with the Vercel CLI. Builds on push are off.

### Drafts by Claude

Off by default, and then the drafts are fixed text. To turn it on, set `WATCHPOST_AI_ENABLED=true` and
`ANTHROPIC_API_KEY`, and start again. Each new alert is then one paid request. Events are sent to Anthropic: email names
are replaced, but addresses, towns and browser texts are not.

### Kubernetes

With a cluster on this computer, such as the one in Docker Desktop:

    docker compose build
    docker tag watchpost-services watchpost-services:local
    docker tag watchpost-web watchpost-web:local
    kubectl -n watchpost delete job setup --ignore-not-found
    kubectl apply -k deploy/local
    kubectl -n watchpost port-forward svc/web 3700:80

## Known limits

- One database is shared by the detector, triage and the console. That's simpler, but they can't change its tables separately.
- Kafka, PostgreSQL and MongoDB have practice passwords or none, one copy each, and no encryption between services.
- Accounts are local. A company would use its own sign-in (OpenID Connect) and require a second factor.
- Sign-in tries are counted by email address, so somebody can lock a person out for ten minutes.
- Rules look backwards from each event. An event that arrives late can be missed by a rule that has already run.
- The TypeScript types follow the Python models by hand.
- The practice attacks prove that the rules work on examples. They say nothing about how well they'd do on real traffic.
