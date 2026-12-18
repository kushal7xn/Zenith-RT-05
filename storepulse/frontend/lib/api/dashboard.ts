import type { Triage, VoiceFields } from "@/components/workflow/types";
import type { FeedbackRow } from "./adapters";

export type Store = {
  store_id: string;
  store_name: string;
  format: string;
  city: string;
  region: string;
};
export type RecordRow = FeedbackRow &
  VoiceFields & {
    store: Store | null;
    triage?: Triage;
  };
export type Overview = {
  total_feedback: number;
  critical_count: number;
  high_count: number;
  safety_count: number;
  emerging_incident_count: number;
  stores: Store[];
  regions: { region: string; feedback_count: number }[];
  trends: { week_start: string; feedback_count: number }[];
};
export type Issue = {
  id: string;
  name: string;
  department: string | null;
  count: number;
  stores: number;
  safety: number;
  escalated: number;
  severity: string;
};
export type Week = {
  week_index: number;
  week_start: string;
  week_end: string;
  volume: number;
  high: number;
  critical: number;
};
export type FlagKey = {
  store_id: string;
  issue_type_id: string;
  as_of_week_start: string;
};
export type Flag = FlagKey & {
  confidence: number;
  store: Store | null;
  taxonomy: { issue_type: string; owner_function: string } | null;
  evidence_ids: string[];
  evidence: RecordRow[];
};
export type Breakdown = {
  weeks: Week[];
  issues: Issue[];
  levels: Record<string, number>;
  stores: Record<string, number>;
  changes: (FlagKey & { current: number | null; previous: number | null })[];
};
