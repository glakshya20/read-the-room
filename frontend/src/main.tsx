import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { io } from "socket.io-client";
import "./index.css";

function App() {
  const [online, setOnline] = useState(false);

  useEffect(() => {
    const socket = io();
    socket.on("connect", () => setOnline(true));
    socket.on("disconnect", () => setOnline(false));
    return () => {
      socket.disconnect();
    };
  }, []);

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-5xl font-black">Read the Room</h1>
      <p role="status" className="text-lg">
        {online ? "Connected. Ready to play." : "Connecting to the server…"}
      </p>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
