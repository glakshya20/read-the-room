import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { QRCodeSVG } from "qrcode.react";
import { io } from "socket.io-client";
import "./index.css";

type Player = { id: string; name: string; score: number; answered: boolean };
type Room = {
  code: string;
  hostId: string;
  state: "lobby" | "question" | "reveal";
  question: { title: string; a: string; b: string } | null;
  result: {
    percentA: number;
    rows: { id: string; guess: number; points: number }[];
  } | null;
  players: Player[];
};

const socket = io({ autoConnect: false });
const invite = new URLSearchParams(location.search).get("room") ?? "";

function App() {
  const [online, setOnline] = useState(false);
  const [room, setRoom] = useState<Room | null>(null);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState(invite.toUpperCase());
  const [choice, setChoice] = useState<number | null>(null);
  const [guess, setGuess] = useState(50);

  useEffect(() => {
    socket.on("connect", () => setOnline(true));
    socket.on("disconnect", () => {
      setOnline(false);
      setRoom(null);
      setError("Connection lost. Join the room again.");
    });
    socket.on("room", (next: Room) => {
      if (next.state !== "question") {
        setChoice(null);
        setGuess(50);
      }
      setRoom(next);
    });
    socket.connect();
    return () => {
      socket.off();
      socket.disconnect();
    };
  }, []);

  function send(event: string, data: object = {}) {
    setError("");
    socket
      .timeout(5000)
      .emit(event, data, (err: Error | null, reply?: { error?: string }) => {
        if (err) setError("The server did not respond. Try again.");
        else if (reply?.error) setError(reply.error);
      });
  }

  const me = room?.players.find((p) => p.id === socket.id);
  const isHost = room?.hostId === socket.id;
  const q = room?.question;

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-4 p-5">
      <h1 className="text-3xl font-extrabold">Read the Room</h1>
      {!online && (
        <p role="status">Connecting. The first load can take a minute.</p>
      )}
      {error && (
        <p role="alert" className="rounded-xl bg-white p-3 text-[#a3122a]">
          {error}
        </p>
      )}

      {!room && (
        <>
          <p>Guess what your colleagues think.</p>
          <input
            className="field"
            aria-label="Your name"
            placeholder="Your name"
            maxLength={16}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <input
            className="field uppercase"
            aria-label="Room code"
            placeholder="Room code"
            maxLength={4}
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
          />
          <button
            className="btn"
            disabled={!online || !name.trim() || code.length !== 4}
            onClick={() => send("join", { name, code })}
          >
            Join room
          </button>
          <button
            className="btn"
            disabled={!online || !name.trim()}
            onClick={() => send("create", { name })}
          >
            Create a new room
          </button>
        </>
      )}

      {room?.state === "lobby" && (
        <section className="flex flex-col items-center gap-3">
          <p>Scan to join, or enter this code</p>
          <p className="text-6xl font-extrabold tracking-widest">{room.code}</p>
          <div className="rounded-xl bg-white p-3">
            <QRCodeSVG
              value={`${location.origin}/?room=${room.code}`}
              size={176}
            />
          </div>
        </section>
      )}

      {room?.state === "question" && q && (
        <section className="flex flex-col gap-4">
          <h2 className="text-2xl font-semibold">{q.title}</h2>
          {me?.answered ? (
            <p role="status">Answer locked. Waiting for the others.</p>
          ) : (
            <>
              <p>What do you pick?</p>
              {[q.a, q.b].map((label, i) => (
                <button
                  key={label}
                  aria-pressed={choice === i}
                  className={`btn ${choice === i ? "ring-4 ring-white" : "opacity-70"}`}
                  onClick={() => setChoice(i)}
                >
                  {choice === i ? "✓ " : ""}
                  {label}
                </button>
              ))}
              <label htmlFor="guess">
                How much of the room picks “{q.a}”? <strong>{guess}%</strong>
              </label>
              <input
                id="guess"
                type="range"
                min={0}
                max={100}
                value={guess}
                onChange={(e) => setGuess(Number(e.target.value))}
                className="h-10 accent-[#ffc933]"
              />
              <button
                className="btn"
                disabled={choice === null}
                onClick={() => send("answer", { choice, guess })}
              >
                Lock in
              </button>
            </>
          )}
        </section>
      )}

      {room?.state === "reveal" && room.result && q && (
        <section className="flex flex-col gap-2">
          <h2 className="text-6xl font-extrabold">{room.result.percentA}%</h2>
          <p>picked “{q.a}”</p>
          <div className="h-5 overflow-hidden rounded-full bg-white/25">
            <div
              className="h-full bg-[#ffc933]"
              style={{ width: `${room.result.percentA}%` }}
            />
          </div>
          {room.result.rows.map((row) => (
            <p key={row.id}>
              {room.players.find((p) => p.id === row.id)?.name} guessed{" "}
              {row.guess}%: +{row.points}
            </p>
          ))}
        </section>
      )}

      {room && (
        <>
          <ul className="divide-y divide-white/20">
            {[...room.players]
              .sort((a, b) => b.score - a.score)
              .map((p) => (
                <li key={p.id} className="flex justify-between py-2">
                  <span>
                    {p.name}
                    {p.id === socket.id && " (you)"}
                    {room.state === "question" && p.answered && " ✓"}
                  </span>
                  <span>{p.score}</span>
                </li>
              ))}
          </ul>
          {isHost && room.state !== "question" && (
            <button
              className="btn"
              disabled={room.players.length < 2}
              onClick={() => send("start")}
            >
              {room.players.length < 2 ? "Waiting for players" : "Start round"}
            </button>
          )}
          {isHost && room.state === "question" && (
            <button className="underline" onClick={() => send("reveal")}>
              Reveal now
            </button>
          )}
        </>
      )}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
