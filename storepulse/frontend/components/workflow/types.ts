export const statuses = {
  open: "Open",
  in_progress: "In progress",
  pending_verification: "Pending verification",
  solved: "Solved",
  reopened: "Reopened",
};
export type Status = keyof typeof statuses;
export type Triage = {
  urgency: "Low" | "Medium" | "High";
  category: string;
  sentiment: "Positive" | "Neutral" | "Negative";
  recommended_action: string;
  provider: "rules" | "groq";
};
export type Classification = {
  triage?: Triage;
  issue_type: string;
  severity: string;
  department: string;
  confidence: number;
  actionable: boolean | number;
  safety_flag: boolean;
  escalate: boolean;
};
export type VoiceFields = {
  input_mode?: "voice" | "text";
  original_transcript?: string | null;
  translated_text?: string | null;
  source_language?: string | null;
};
export type Issue = VoiceFields & {
  id: string;
  feedback_id: string;
  store_id: string;
  status: Status;
  updated_at: string;
  staff_note?: string | null;
  manager_note?: string | null;
  feedback:
    | (VoiceFields &
        Classification & {
          text: string;
          channel: string;
          image_url?: string | null;
        })
    | null;
};
export type Submission = VoiceFields & {
  feedback_id: string;
  classification: Classification;
  resolution: { id: string; status: Status };
};
export type Account = {
  role: string;
  store_id: string | null;
  full_name: string | null;
};
