import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";

type Seat = { id: string; name: string; score: number; through: boolean };
export type Tour = {
  code: string;
  state: "lobby" | "playing" | "finished";
  stage: number;
  champion: string;
  names: string[];
  tables: {
    code: string;
    done: boolean;
    round: number;
    secondsLeft: number;
    players: Seat[];
  }[];
};

type Props = {
  tour: Tour;
  myId: string;
  onStart: () => void;
  onLeave: () => void;
  onBots: () => void;
  onAgain: () => void;
};

export function Bracket({
  tour,
  myId,
  onStart,
  onLeave,
  onBots,
  onAgain,
}: Props) {
  const isHost = myId === "";
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    setElapsed(0);
    const timer = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [tour]);
  return (
    <section className="flex flex-col gap-3">
      {tour.state === "lobby" && (
        <>
          <p className="text-6xl font-extrabold tracking-widest">{tour.code}</p>
          {isHost && (
            <div className="self-start rounded-xl bg-white p-3">
              <QRCodeSVG
                value={`${location.origin}/?room=${tour.code}`}
                size={220}
              />
            </div>
          )}
          <p>{tour.names.length} joined</p>
          <p className="break-words">{tour.names.join(", ")}</p>
          {isHost && tour.names.length < 9 && (
            <button className="link" onClick={onBots}>
              Trying it alone? Fill with demo bots
            </button>
          )}
          {isHost ? (
            <button
              className="btn"
              disabled={tour.names.length < 3}
              onClick={onStart}
            >
              Start tournament
            </button>
          ) : (
            <p>You’re in. Waiting for the host to start.</p>
          )}
        </>
      )}
      {tour.state === "finished" && (
        <h2 className="text-4xl font-extrabold">{tour.champion} wins</h2>
      )}
      {tour.state === "finished" && isHost && (
        <button className="btn" onClick={onAgain}>
          Play again
        </button>
      )}
      {tour.state === "playing" && (
        <h2 className="text-2xl font-semibold">
          {tour.tables.length === 1 ? "The final" : `Stage ${tour.stage}`}
        </h2>
      )}
      {tour.state === "playing" && !isHost && (
        <p role="status">
          You’re not at a table in this stage. Follow the scores here.
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {tour.tables.map((t, i) => (
          <div key={t.code} className="rounded-xl bg-white/10 p-3">
            <h3 className="font-semibold">
              Table {i + 1}:{" "}
              {t.done
                ? "finished"
                : `question ${t.round}, ${Math.max(0, t.secondsLeft - elapsed)}s`}
            </h3>
            {t.players.map((p) => (
              <p key={p.id} className="flex justify-between">
                <span>
                  {p.through ? "★ " : ""}
                  {p.name}
                </span>
                <span>{p.score}</span>
              </p>
            ))}
          </div>
        ))}
      </div>
      <button className="link" onClick={onLeave}>
        Leave tournament
      </button>
    </section>
  );
}
