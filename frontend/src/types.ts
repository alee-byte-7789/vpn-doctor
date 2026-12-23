export type CheckStatus = "pass" | "warn" | "fail" | "skip";
export type Health = "healthy" | "warning" | "critical" | "unknown";

export interface Client {
  id: string;
  name: string;
  vpn_type: "wireguard" | "openvpn" | "other";
  mode: "real" | "simulated";
  interface: string;
  config_path: string | null;
  endpoint_host: string | null;
  endpoint_port: number | null;
  tunnel_peer_ip: string | null;
  dns_test_host: string;
  sim_scenario: string | null;
  desired_state: "up" | "down";
  auto_discovered: boolean;
  status: "connected" | "disconnected" | "unknown";
  health: Health;
  local_address: string | null;
  connected_since: string | null;
  last_checked_at: string | null;
  last_latency_ms: number | null;
  last_packet_loss: number | null;
  issue_count: number;
  created_at: string;
  uptime_seconds: number | null;
  latency_trend: (number | null)[];
}

export interface CheckResult {
  key: string;
  name: string;
  status: CheckStatus;
  source: "real" | "simulated" | "history";
  message: string;
  value: number | null;
  unit: string | null;
  details: Record<string, unknown>;
  duration_ms: number;
}

export interface Finding {
  code: string;
  severity: "critical" | "warning" | "info";
  title: string;
  explanation: string;
  recommendations: string[];
  checks: string[];
  simulated: boolean;
}

export interface Run {
  id: number;
  client_id: string;
  started_at: string;
  duration_ms: number;
  trigger: "scheduled" | "manual";
  simulated: boolean;
  overall: Health;
  results: CheckResult[];
  findings: Finding[];
}

export interface ConnEvent {
  id: number;
  client_id: string;
  client_name: string | null;
  timestamp: string;
  event_type: string;
  message: string;
  error: string | null;
  simulated: boolean;
}

export interface Summary {
  total: number;
  connected: number;
  disconnected: number;
  with_issues: number;
  unknown: number;
  simulated: number;
  avg_latency_ms: number | null;
  events_24h: number;
  unexpected_disconnects_24h: number;
  last_sweep_at: string | null;
}

export interface SystemInfo {
  platform: string;
  tools: Record<string, boolean>;
  check_interval_s: number;
  tunnel_control_enabled: boolean;
  latency_warn_ms: number;
  scenarios: Record<string, string>;
  simulation_enabled: boolean;
  latency_fallback_target: string;
  traffic_interval_s: number;
}

export type ClientInput = Pick<
  Client,
  "name" | "vpn_type" | "mode" | "interface" | "config_path" | "endpoint_host" | "endpoint_port" | "tunnel_peer_ip" | "dns_test_host" | "sim_scenario"
>;

export interface HostIface {
  name: string;
  description: string;
  kind: "vpn" | "wifi" | "ethernet" | "loopback" | "virtual" | "other";
  vpn_brand: string | null;
  vpn_type: "wireguard" | "openvpn" | "other" | null;
  up: boolean;
  addresses: string[];
  rx_bytes: number | null;
  tx_bytes: number | null;
  mac: string | null;
  link_speed: string | null;
  rx_bps?: number;
  tx_bps?: number;
  rx_hist?: number[];
  tx_hist?: number[];
}

export interface Rate {
  rx_bps: number;
  tx_bps: number;
  rx_hist: number[];
  tx_hist: number[];
}
