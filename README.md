# Read the Room

A break-time guessing game about your colleagues. Each player joins from a phone browser.

**Live:** https://read-the-room-csby.onrender.com (the first load may take about a minute)

## Try it alone
- **Small team:** enter a name, **Create a new room**, **Playing solo? Add demo bots**, **Start match**.
- **Tournament:** **Host an office tournament**, **Fill with demo bots**, **Start tournament**.

## Rules
- Each question has two options. Pick yours, then guess what percentage of the room picks the first.
- Score = 100 minus the gap between your guess and the real percentage.
- A match is 5 questions, 30 seconds each, for 3 to 8 players.
- Tournament: players split into tables of up to 8, the top 2 advance until one final table. Ties go to the faster total answer time.

## Choices and trade-offs
| Choice | Why | Cost |
| --- | --- | --- |
| Guessing game with taps and a slider | No typing, no reflexes, starts conversations | A fixed, small question list |
| Server owns timer, answers and scores | Phones cannot alter results or see others' choices | Every action needs a connection |
| FastAPI, Socket.IO, React | Familiar to me, rooms and reconnection built in | One language on each side |
| State in memory, one instance | Simplest thing that works at office scale | A restart or deploy clears all games |
| Nickname and room code, no accounts | Join in seconds | Anyone with the code can join |
| Seat token in sessionStorage | Survives refresh; tabs stay separate | Closing the tab loses the seat |

## How it fits together
- `game.py` and `tournament.py` hold the rules with no network code, so they are tested directly.
- `main.py` turns socket events (`create`, `host`, `join`, `resume`, `start`, `answer`, `leave`, `bots`, `again`) into rule calls, then sends `room` or `tournament` snapshots.
- A clock loop twice a second handles timeouts, host handover and stage changes.

## Quality and security
- Unit and socket integration tests, lint and build in CI.
- Input validation, per-connection rate limit, CSP and HSTS headers, API docs disabled.
- Local load test, 96 players in rooms of 8: p95 answer latency 67 ms (run before the last UI and bot changes; not a live-server figure).

## Known limits and next steps
- Rate limiting is per connection, not per IP.
- To run several instances: Socket.IO Redis adapter, shared room state in Redis, and sticky sessions or WebSocket-only transport.
- Next: custom question packs, saved results, tracing.

## AI use
I used Claude to plan the project, propose the game idea, and write most of the code and tests. I also compared the plan with a Gemini draft. I ran, deployed and checked it myself.

## Run locally
Create and activate the backend environment from the repository root.

On macOS/Linux:
```sh
cd backend
python -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Then, in either shell:
```sh
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

In a second terminal, from the repository root:
```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

Tests: in `backend`, run `ruff check .` and `pytest`.
