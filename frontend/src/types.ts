export type AgentStatus = "running" | "idle" | "done" | "failed";

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
}

export interface TodoItem {
  content: string;
  status: "pending" | "in_progress" | "completed";
  activeForm?: string;
}

export interface AgentInfo {
  session_id: string;
  project_dir: string;
  parent_session_id: string | null;
  role: string;
  task_description: string;
  task_prompt: string;
  status: AgentStatus;
  started_at: string;
  last_activity_at: string;
  finished_at: string | null;
  last_action: string;
  cwd: string;
  git_branch: string;
  model: string;
  tokens: TokenUsage;
  message_count: number;
  tool_call_count: number;
  todos: TodoItem[];
  is_background: boolean;
  transcript_path: string;
}

export interface DashboardState {
  agents: Record<string, AgentInfo>;
  last_updated: string;
}
