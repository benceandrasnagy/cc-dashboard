import { useMemo } from "react";
import { AgentCard } from "./components/AgentCard";
import { HeaderBar } from "./components/HeaderBar";
import { TodoPanel } from "./components/TodoPanel";
import { useDashboardState } from "./hooks/useEventStream";
import type { AgentInfo } from "./types";

const STATUS_ORDER: Record<string, number> = {
  running: 0,
  idle: 1,
  done: 2,
  failed: 3,
};

export default function App() {
  const { state, connected } = useDashboardState();

  const agents = useMemo<AgentInfo[]>(
    () =>
      Object.values(state.agents).sort((a, b) => {
        const so = STATUS_ORDER[a.status] - STATUS_ORDER[b.status];
        if (so !== 0) return so;
        return new Date(b.last_activity_at).getTime() - new Date(a.last_activity_at).getTime();
      }),
    [state.agents],
  );

  // Pick the orchestrator: an agent that has spawned subagents OR longest-running main session
  const orchestrator = useMemo<AgentInfo | null>(() => {
    const candidates = agents.filter((a) => a.role === "main" || !a.parent_session_id);
    if (candidates.length === 0) return null;
    // Prefer one that has todos
    const withTodos = candidates.find((a) => a.todos.length > 0);
    if (withTodos) return withTodos;
    return candidates[0];
  }, [agents]);

  return (
    <div className="min-h-screen flex flex-col">
      <HeaderBar agents={agents} connected={connected} />
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-4 p-4">
        <TodoPanel orchestrator={orchestrator} />
        <section className="grid gap-4 grid-cols-1 md:grid-cols-2 xl:grid-cols-3 content-start">
          {agents.length === 0 ? (
            <div className="col-span-full text-center text-zinc-500 py-16">
              <div className="text-lg mb-2">No active sessions</div>
              <div className="text-sm">
                Start a Claude Code session to see it appear here in real time.
              </div>
            </div>
          ) : (
            agents.map((a) => <AgentCard key={a.session_id} agent={a} />)
          )}
        </section>
      </main>
    </div>
  );
}
