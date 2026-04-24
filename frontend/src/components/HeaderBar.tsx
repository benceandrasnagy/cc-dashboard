import type { AgentInfo } from "../types";
import { formatTokens } from "../lib/format";

export function HeaderBar({
  agents,
  connected,
}: {
  agents: AgentInfo[];
  connected: boolean;
}) {
  const running = agents.filter((a) => a.status === "running").length;
  const idle = agents.filter((a) => a.status === "idle").length;
  const done = agents.filter((a) => a.status === "done").length;
  const failed = agents.filter((a) => a.status === "failed").length;
  const totalTokens = agents.reduce(
    (acc, a) =>
      acc +
      a.tokens.input_tokens +
      a.tokens.output_tokens +
      a.tokens.cache_read_input_tokens +
      a.tokens.cache_creation_input_tokens,
    0,
  );

  return (
    <header className="flex items-center justify-between px-6 py-3 border-b border-zinc-800 bg-zinc-900/60 backdrop-blur sticky top-0 z-10">
      <div className="flex items-center gap-3">
        <div className="text-lg font-semibold tracking-tight">cc-dashboard</div>
        <span
          className={`inline-block w-2 h-2 rounded-full ${
            connected ? "bg-emerald-400 animate-pulse" : "bg-rose-500"
          }`}
          title={connected ? "Connected" : "Disconnected"}
        />
      </div>
      <div className="flex items-center gap-6 text-sm">
        <Stat label="Running" value={running} dot="bg-emerald-400" />
        <Stat label="Idle" value={idle} dot="bg-amber-400" />
        <Stat label="Done" value={done} dot="bg-sky-400" />
        {failed > 0 && <Stat label="Failed" value={failed} dot="bg-rose-500" />}
        <div className="text-zinc-400">
          Total tokens:{" "}
          <span className="text-zinc-100 font-mono">{formatTokens(totalTokens)}</span>
        </div>
      </div>
    </header>
  );
}

function Stat({ label, value, dot }: { label: string; value: number; dot: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className={`inline-block w-2 h-2 rounded-full ${dot}`} />
      <span className="text-zinc-400">{label}:</span>
      <span className="text-zinc-100 font-mono">{value}</span>
    </div>
  );
}
