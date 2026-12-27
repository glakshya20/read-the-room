import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { QRCodeSVG } from "qrcode.react";
import { io } from "socket.io-client";
import "./index.css";
import { Bracket, type Tour } from "./Bracket";

type Player = {
  id: string;
  name: string;
  score: number;
  answered: boolean;
  online: boolean;
};
type Room = {
  code: string;
  hostId: string;
  state: "lobby" | "question" | "reveal" | "finished";
  round: number;
  rounds: number;
  secondsLeft: number;
  question: { title: string; a: string; b: string } | null;
  result: {
    percentA: number | null;
    rows: { id: string; guess: number; points: number }[];
  } | null;
  players: Player[];
};

const socket = io({ autoConnect: false });
const SEAT = "seat"; // sessionStorage: survives a refresh, separate in every tab
type Seat = { code: string; token: string; playerId: string };
function savedSeat(): Seat | null {
  try {
    return JSON.parse(sessionStorage.getItem(SEAT) ?? "null");
  } catch {
    return null;
  }
}
const invite = new URLSearchParams(location.search).get("room") ?? "";

function App() {
  const [online, setOnline] = useState(false);
  const [table, setRoom] = useState<Room | null>(null);
  const [tour, setTour] = useState<Tour | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState(invite.toUpperCase());
  const [choice, setChoice] = useState<number | null>(null);
  const [guess, setGuess] = useState(50);

  const [myId, setMyId] = useState("");
  const [left, setLeft] = useState(0);

  useEffect(() => {
    socket.on("connect", () => {
      setOnline(true);
      const seat = savedSeat();
      if (!seat) return;
      socket.emit("resume", seat, (reply: { error?: string }) => {
        if (reply.error) {
          sessionStorage.removeItem(SEAT);
          setRoom(null);
          setTour(null);
          setError(reply.error);
        } else {
          setMyId(seat.playerId);
          setError("");
        }
      });
    });
    socket.on("disconnect", () => setOnline(false));
    socket.on("room", (next: Room) => {
      setRoom(next);
      setLeft(next.secondsLeft);
    });
    socket.on("tournament", setTour);
    socket.connect();
    const timer = setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000);
    return () => {
      clearInterval(timer);
      socket.off();
      socket.disconnect();
    };
  }, []);

  useEffect(() => {
    setChoice(null);
    setGuess(50);
  }, [table?.code, table?.round]);

  type Reply = {
    error?: string;
    code?: string;
    token?: string;
    playerId?: string;
  };
  function send(event: string, data: object = {}) {
    setError("");
    setBusy(true);
    socket
      .timeout(5000)
      .emit(event, data, (err: Error | null, reply?: Reply) => {
        setBusy(false);
        if (err) setError("The server did not respond. Try again.");
        else if (reply?.error) setError(reply.error);
        else if (event === "leave") {
          sessionStorage.removeItem(SEAT);
          setRoom(null);
          setTour(null);
        } else if (reply?.token && reply.playerId !== undefined) {
          setMyId(reply.playerId);
          const seat = {
            code: reply.code,
            token: reply.token,
            playerId: reply.playerId,
          };
          sessionStorage.setItem(SEAT, JSON.stringify(seat));
        }
      });
  }

  // In a tournament, show a table only while you are sitting at a current one.
  const atTable = tour?.tables.some(
    (t) => t.code === table?.code && t.players.some((p) => p.id === myId),
  );
  const room = !tour || atTable ? table : null;
  const me = room?.players.find((p) => p.id === myId);
  const isHost = room?.hostId === myId;
  const q = room?.question;

  return (
    <main
      className={`mx-auto flex min-h-dvh flex-col gap-4 break-words p-5 pb-10 ${tour && myId === "" ? "max-w-3xl" : "max-w-md"}`}
    >
      <h1 className="text-3xl font-extrabold">Read the Room</h1>
      {!online && (
        <p role="status">Connecting. The first load can take a minute.</p>
      )}
      {room && room.round > 0 && room.state !== "finished" && (
        <p className="flex justify-between">
          <span>
            Question {room.round} of {room.rounds}
          </span>
          <span role="timer">{left}s</span>
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-xl bg-white p-3 text-[#a3122a]">
          {error}
        </p>
      )}

      {!room && !tour && (
        <>
          <ol className="list-inside list-decimal">
            <li>Pick your own answer.</li>
            <li>Guess how much of the room picks the first one.</li>
            <li>The closer your guess, the more points.</li>
          </ol>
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
            disabled={busy || !online || !name.trim() || code.length !== 4}
            onClick={() => send("join", { name, code })}
          >
            Join room
          </button>
          <button
            className="btn"
            disabled={busy || !online || !name.trim()}
            onClick={() => send("create", { name })}
          >
            Create a new room
          </button>
          <button
            className="underline"
            disabled={busy || !online}
            onClick={() => send("host")}
          >
            Host an office tournament
          </button>
        </>
      )}

      {tour && !room && (
        <Bracket
          tour={tour}
          myId={myId}
          onStart={() => send("start")}
          onLeave={() => send("leave")}
          onBots={() => send("bots")}
        />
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
                disabled={busy || !online || choice === null}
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
          <h2 className="text-6xl font-extrabold">
            {room.result.percentA === null
              ? "No answers"
              : `${room.result.percentA}%`}
          </h2>
          {room.result.percentA !== null && <p>picked “{q.a}”</p>}
          <div className="h-5 overflow-hidden rounded-full bg-white/25">
            <div
              className="h-full bg-[#ffc933]"
              style={{ width: `${room.result.percentA ?? 0}%` }}
            />
          </div>
          {!room.result.rows.some((row) => row.id === myId) && (
            <p>You didn’t answer this one.</p>
          )}
          {room.result.rows.map((row) => (
            <p key={row.id}>
              {room.players.find((p) => p.id === row.id)?.name} guessed{" "}
              {row.guess}%: +{row.points}
            </p>
          ))}
        </section>
      )}

      {room?.state === "finished" && (
        <h2 className="text-3xl font-extrabold">Final scores</h2>
      )}

      {room?.state === "lobby" && (
        <p role="status">
          {room.players.length} of 8 joined. A match needs at least 3.
        </p>
      )}
      {tour?.state === "playing" && room?.state === "finished" && (
        <p role="status">Table finished. Waiting for the other tables.</p>
      )}

      {room?.state === "lobby" &&
        !tour &&
        isHost &&
        room.players.length < 3 && (
          <button
            className="underline"
            disabled={busy}
            onClick={() => send("bots")}
          >
            Playing solo? Add demo bots
          </button>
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
                    {p.id === myId && " (you)"}
                    {room.state === "question" && p.answered && " ✓"}
                    {!p.online && " (away)"}
                  </span>
                  <span>{p.score}</span>
                </li>
              ))}
          </ul>
          {!tour &&
            isHost &&
            (room.state === "lobby" || room.state === "finished") && (
              <button
                className="btn"
                disabled={room.players.filter((p) => p.online).length < 3}
                onClick={() => send("start")}
              >
                {room.players.filter((p) => p.online).length < 3
                  ? "Waiting for 3 players"
                  : room.state === "lobby"
                    ? "Start match"
                    : "Play again"}
              </button>
            )}
          <button
            className="underline"
            onClick={() =>
              confirm("Leave? You will lose your seat.") && send("leave")
            }
          >
            {tour ? "Leave tournament" : "Leave room"}
          </button>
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
