import { useEffect, useRef, useState } from "react";

interface Props {
  open: boolean;
  agentRole: string;
  queuedPrompt: string;
  onClose: () => void;
  onSubmit: (text: string, submit: boolean) => Promise<void>;
}

export function PromptModal({ open, agentRole, queuedPrompt, onClose, onSubmit }: Props) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (open) {
      setText(queuedPrompt || "");
      setError(null);
      // Defer so the textarea is mounted before we try to focus it.
      requestAnimationFrame(() => textareaRef.current?.focus());
    }
  }, [open, queuedPrompt]);

  if (!open) return null;

  const send = async (submit: boolean) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit(trimmed, submit);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg bg-zinc-900 border border-zinc-700 rounded-xl shadow-2xl p-5 flex flex-col gap-3"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-zinc-100">
            Send prompt → <span className="text-zinc-400 font-mono">{agentRole}</span>
          </h2>
          <button
            onClick={onClose}
            className="text-zinc-500 hover:text-zinc-200 text-lg leading-none"
            aria-label="Close"
          >
            ×
          </button>
        </div>
        <textarea
          ref={textareaRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
              e.preventDefault();
              void send(true);
            }
          }}
          placeholder="Type a prompt. ⌘/Ctrl+Enter to send."
          rows={6}
          className="w-full bg-zinc-950 border border-zinc-700 rounded-lg p-3 text-sm text-zinc-100 font-mono resize-y focus:outline-none focus:border-zinc-500"
          disabled={busy}
        />
        {error && (
          <div className="text-xs text-rose-400 font-mono whitespace-pre-wrap break-all">
            {error}
          </div>
        )}
        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            onClick={onClose}
            disabled={busy}
            className="px-3 py-1.5 text-xs rounded-md border border-zinc-700 text-zinc-300 hover:bg-zinc-800 disabled:opacity-40"
          >
            Cancel
          </button>
          <button
            onClick={() => void send(false)}
            disabled={busy || !text.trim()}
            className="px-3 py-1.5 text-xs rounded-md border border-amber-700/50 text-amber-200 hover:bg-amber-900/30 disabled:opacity-40"
            title="Buffer the prompt — Resume will send it later."
          >
            Queue
          </button>
          <button
            onClick={() => void send(true)}
            disabled={busy || !text.trim()}
            className="px-3 py-1.5 text-xs rounded-md bg-emerald-600/80 text-white hover:bg-emerald-600 disabled:opacity-40"
          >
            {busy ? "Sending…" : "Send now"}
          </button>
        </div>
      </div>
    </div>
  );
}
