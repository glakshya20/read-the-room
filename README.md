# Read the Room
A multiplayer guessing game for the workplace. An 8-question match for 3 to 8 players, with a server timer and reconnect. Join by code or QR. Office tournaments split into tables; the top two advance until a final. Ties go to the faster total answer time.

Live: https://read-the-room-csby.onrender.com (the first load may take about a minute).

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
