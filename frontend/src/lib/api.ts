// Thin wrapper over the control endpoints. Surfaces the backend's error
// detail back to the caller so the UI can toast a real message instead of a
// generic "request failed".

async function post(path: string, body?: unknown): Promise<void> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const j = await res.json();
      if (j?.detail) detail = String(j.detail);
    } catch {
      // non-JSON error body — keep the status line
    }
    throw new Error(detail);
  }
}

export const agentApi = {
  kill: (sid: string, force = false) => post(`/api/agents/${sid}/kill`, { force }),
  interrupt: (sid: string) => post(`/api/agents/${sid}/interrupt`),
  resume: (sid: string) => post(`/api/agents/${sid}/resume`),
  prompt: (sid: string, text: string, submit: boolean) =>
    post(`/api/agents/${sid}/prompt`, { text, submit }),
  recover: (sid: string) => post(`/api/agents/${sid}/recover`),
};
