import { useEffect, useState } from "react";
import type { AgentInfo } from "../types";
import { formatElapsed, formatTokens, relativeAge } from "../lib/format";

const statusStyles: Record<string, { ring: string; dot: string; label: string }> = {
  running: { ring: "ring-emerald-500/40", dot: "bg-emerald-400 animate-pulse", label: "running" },
  idle: { ring: "ring-amber-500/40", dot: "bg-amber-400", label: "idle" },
  done: { ring: "ring-sky-500/40", dot: "bg-sky-400", label: "done" },
  failed: { ring: "ring-rose-500/50", dot: "bg-rose-500", label: "failed" },
};

const roleColors: Record<string, string> = {
  main: "bg-violet-500/15 text-violet-300 border-violet-500/30",
  developer: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  "developer-1": "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  "developer-2": "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  reviewer: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  qa: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  security: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  devops: "bg-pink-500/15 text-pink-300 border-pink-500/30",
  planner: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  architect: "bg-blue-500/15 text-blue-300 border-blue-500/30",
};

function roleClasses(role: string): string {
  return (
    roleColors[role] || "bg-zinc-700/30 text-zinc-300 border-zinc-600/40"
  );
}

export function AgentCard({ agent }: { agent: AgentInfo }) {
  const s = statusStyles[agent.status] ?? statusStyles.idle;
  // Tick once per second so elapsed times stay live
  const [, setTick] = useState(0);
  useEffect(() => {
    if (agent.status !== "running") return;
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, [agent.status]);

  const totalTokens =
    agent.tokens.input_tokens +
    agent.tokens.output_tokens +
    agent.tokens.cache_read_input_tokens +
    agent.tokens.cache_creation_input_tokens;

  const todoDone = agent.todos.filter((t) => t.status === "completed").length;
  const todoTotal = agent.todos.length;
  const todoActive = agent.todos.find((t) => t.status === "in_progress");

  return (
    <div
      className={`rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 ring-1 ${s.ring} flex flex-col gap-3`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className={`inline-block w-2 h-2 rounded-full ${s.dot}`} />
          <span
            className={`px-2 py-0.5 text-xs rounded-full border ${roleClasses(agent.role)} font-medium`}
          >
            {agent.role}
          </span>
          {agent.is_background && (
            <span className="px-2 py-0.5 text-[10px] rounded-full border border-zinc-700 text-zinc-400">
              bg
            </span>
          )}
        </div>
        <div className="text-xs text-zinc-500 font-mono shrink-0">{s.label}</div>
      </div>

      <div className="text-sm text-zinc-100 font-medium leading-snug line-clamp-2">
        {agent.task_description || agent.task_prompt.slice(0, 120) || (
          <span className="text-zinc-500 italic">no task description yet</span>
        )}
      </div>

      <div className="text-xs text-zinc-400 font-mono truncate" title={agent.last_action}>
        {agent.last_action || "—"}
      </div>

      {todoTotal > 0 && (
        <div className="space-y-1">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>
              Todos: <span className="text-zinc-200 font-mono">{todoDone}/{todoTotal}</span>
            </span>
            {todoActive && (
              <span className="text-emerald-300/80 truncate ml-2 max-w-[55%]">
                ▸ {todoActive.activeForm || todoActive.content}
              </span>
            )}
          </div>
          <div className="h-1 bg-zinc-800 rounded overflow-hidden">
            <div
              className="h-full bg-emerald-500/70"
              style={{ width: `${todoTotal ? (todoDone / todoTotal) * 100 : 0}%` }}
            />
          </div>
        </div>
      )}

      <div className="grid grid-cols-3 gap-3 text-xs pt-1 border-t border-zinc-800">
        <Metric
          label="elapsed"
          value={formatElapsed(agent.started_at, agent.finished_at)}
        />
        <Metric label="tokens" value={formatTokens(totalTokens)} />
        <Metric label="msgs/tools" value={`${agent.message_count}/${agent.tool_call_count}`} />
      </div>

      <div className="flex items-center justify-between text-[10px] text-zinc-500 font-mono">
        <span className="truncate" title={agent.cwd}>
          {agent.cwd ? agent.cwd.replace(/^\/Users\/[^/]+/, "~") : ""}
          {agent.git_branch && ` · ${agent.git_branch}`}
        </span>
        <span>{relativeAge(agent.last_activity_at)}</span>
      </div>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-zinc-500 text-[10px] uppercase tracking-wide">{label}</span>
      <span className="text-zinc-100 font-mono">{value}</span>
    </div>
  );
}
