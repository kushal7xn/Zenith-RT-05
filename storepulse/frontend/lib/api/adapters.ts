export type FeedbackRow = {
  feedback_id: string;
  channel: string | null;
  created_at: string | null;
  store_id: string | null;
  rating: number | null;
  text: string | null;
  issue_type_id: string;
  issue_type: string | null;
  department: string | null;
  severity: "low" | "medium" | "high" | "critical";
  actionable: number;
  confidence: number | null;
  safety_flag: boolean | null;
  escalate: boolean | null;
  image_url?: string | null;
};

export type FeedResponse = {
  items: FeedbackRow[];
  limit: number;
  offset: number;
  status: string;
};

export type OverviewResponse = {
  total_feedback: number | null;
  critical_count: number | null;
  high_count: number | null;
  emerging_incident_count: number | null;
  alerts: FeedbackRow[];
  status: string;
};
