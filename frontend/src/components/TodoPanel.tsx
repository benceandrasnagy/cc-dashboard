import type { AgentInfo, TodoItem } from "../types";

export function TodoPanel({ orchestrator }: { orchestrator: AgentInfo | null }) {
  if (!orchestrator) {
    return (
      <aside className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 text-sm text-zinc-500">
        No active orchestrator session.
      </aside>
    );
  }
  const todos = orchestrator.todos;
  return (
    <aside className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 flex flex-col gap-3 min-w-0">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-zinc-200">Central task list</h2>
        <span className="text-xs text-zinc-500 font-mono">
          {todos.filter((t) => t.status === "completed").length}/{todos.length}
        </span>
      </div>
      {todos.length === 0 ? (
        <div className="text-xs text-zinc-500 italic">No todos tracked yet.</div>
      ) : (
        <ul className="space-y-1.5">
          {todos.map((t, i) => (
            <TodoRow key={i} todo={t} />
          ))}
        </ul>
      )}
    </aside>
  );
}

function TodoRow({ todo }: { todo: TodoItem }) {
  const icon =
    todo.status === "completed" ? "✓" : todo.status === "in_progress" ? "▸" : "○";
  const cls =
    todo.status === "completed"
      ? "text-zinc-500 line-through"
      : todo.status === "in_progress"
        ? "text-emerald-300"
        : "text-zinc-300";
  const label =
    todo.status === "in_progress" ? todo.activeForm || todo.content : todo.content;
  return (
    <li className={`text-sm flex gap-2 items-start ${cls}`}>
      <span className="font-mono w-4 shrink-0">{icon}</span>
      <span className="leading-snug">{label}</span>
    </li>
  );
}
