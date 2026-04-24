import { useEffect, useState } from "react";
import type { AgentInfo, DashboardState } from "../types";

const ENDPOINT = "/api/events";

export function useDashboardState(): {
  state: DashboardState;
  connected: boolean;
} {
  const [state, setState] = useState<DashboardState>({
    agents: {},
    last_updated: new Date().toISOString(),
  });
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let es: EventSource | null = null;
    let cancelled = false;

    const connect = () => {
      es = new EventSource(ENDPOINT);
      es.addEventListener("open", () => setConnected(true));
      es.addEventListener("error", () => {
        setConnected(false);
        if (!cancelled) {
          setTimeout(() => {
            es?.close();
            connect();
          }, 1500);
        }
      });
      es.addEventListener("state", (e) => {
        try {
          const data = JSON.parse((e as MessageEvent).data) as DashboardState;
          setState(data);
        } catch {}
      });
      es.addEventListener("tick", (e) => {
        try {
          const data = JSON.parse((e as MessageEvent).data) as DashboardState;
          setState(data);
        } catch {}
      });
      const applyAgent = (e: MessageEvent) => {
        try {
          const agent = JSON.parse(e.data) as AgentInfo;
          setState((prev) => ({
            ...prev,
            agents: { ...prev.agents, [agent.session_id]: agent },
            last_updated: new Date().toISOString(),
          }));
        } catch {}
      };
      es.addEventListener("agent_update", applyAgent as EventListener);
      es.addEventListener("agent_finished", applyAgent as EventListener);
    };

    connect();
    return () => {
      cancelled = true;
      es?.close();
    };
  }, []);

  return { state, connected };
}
