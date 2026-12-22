export interface AgentStep {
  step: 'schema_introspection' | 'sql_planning' | 'execution' | 'self_healing' | 'visualization_synthesis';
  status: 'in_progress' | 'completed' | 'retry' | 'repaired';
  message: string;
  attempt?: number;
  data?: any;
}

export interface KeyMetric {
  label: string;
  value: string;
  trend?: 'positive' | 'negative' | 'neutral';
}

export interface ChartConfig {
  title: string;
  chart_type: 'bar' | 'line' | 'area' | 'pie' | 'metric_cards' | 'table';
  x_axis_key: string;
  y_axis_keys: string[];
  series_names?: string[];
  color_palette?: string[];
  executive_summary: string;
  key_metrics?: KeyMetric[];
  suggested_followups?: string[];
}

export interface QueryResultPayload {
  user_query: string;
  sql_query: string;
  execution_time_ms: number;
  total_pipeline_latency_ms: number;
  rows_scanned: number;
  total_rows: number;
  truncated?: boolean;
  columns: string[];
  rows: Record<string, any>[];
  chart_spec: ChartConfig;
  database_mode: string;
}

export interface HealthResponse {
  status: string;
  service: string;
  version?: string;
  database_mode: string;
  storage_mode?: 'memory' | 'disk';
  db_file?: string;
  is_cloud_clickhouse?: boolean;
  active_template?: string;
  available_templates?: string[];
  gemini_active: boolean;
  llm_configured?: boolean;
  model: string;
  allowed_models?: string[];
}

export interface TableInfo {
  columns: { name: string; type: string }[];
  sample_rows: Record<string, any>[];
  row_count: number;
}

export interface SchemaResponse {
  mode: string;
  is_cloud_clickhouse?: boolean;
  active_template?: string;
  available_templates?: string[];
  tables: Record<string, TableInfo>;
}

export type ThemeMode = 'light' | 'dark';

export interface PinnedDashboardCard {
  id: string;
  title: string;
  user_query: string;
  chart_type: 'bar' | 'line' | 'area' | 'pie' | 'metric_cards' | 'table';
  chart_spec: ChartConfig;
  rows: Record<string, any>[];
  columns: string[];
  pinnedAt: string;
  execution_time_ms?: number;
  template?: string;
}

export type ActiveView = 'workbench' | 'dashboard';

