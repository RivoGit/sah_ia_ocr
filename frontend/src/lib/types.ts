export type FieldType = "text" | "number" | "amount" | "date" | "boolean" | "table";

export interface Column {
  key: string;
  label: string;
  type: Exclude<FieldType, "table">;
  description?: string;
}

export interface Field {
  key: string;
  label: string;
  type: FieldType;
  description?: string;
  required?: boolean;
  columns?: Column[];
}

export interface Template {
  id: string;
  code: string;
  name: string;
  description: string;
  icon: string;
  instructions: string;
  fields: Field[];
  checks: { type: string; label?: string }[];
  is_system: boolean;
}

export type DocStatus = "uploaded" | "queued" | "processing" | "review" | "validated" | "failed" | "insufficient_credits";

export interface Doc {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  page_count: number;
  native_pages: number;
  mode: "fast" | "accurate";
  status: DocStatus;
  status_label: string;
  error: string | null;
  auto_template: boolean;
  template_id: string | null;
  template_name: string | null;
  credits_estimated: number;
  credits_charged: number;
  issues_count: number | null;
  created_at: string;
  processed_at: string | null;
}

export type Row = Record<string, string | number | null | number[] | undefined> & { _confidence?: number; _pages?: number[]; _end_page?: number };

export interface FieldValue {
  value: string | null | Row[];
  confidence: number;
  corrected?: boolean;
}

export interface Issue {
  field: string;
  row?: number;
  column?: string;
  level: "error" | "warning";
  message: string;
  check?: boolean;
}

export interface Extraction {
  id: string;
  data: Record<string, FieldValue>;
  issues: Issue[];
  status: "review" | "validated";
  reviewed_at: string | null;
}

export interface Credits {
  monthly: number;
  pack: number;
  held: number;
  total: number;
  available: number;
  unlimited: boolean;
}

export interface OrganizationRef {
  id: string;
  name: string;
  read_only: boolean;
}

export interface Me {
  user: { id: string; email: string; full_name: string; is_superadmin: boolean; email_verified: boolean };
  /** can_manage : page « Organisations » ; blocked : raison pour laquelle l'utilisateur n'a plus accès aux organisations. */
  account: { role: "owner" | "member"; can_manage: boolean; blocked: string | null };
  /** Organisation ouverte ; null si l'utilisateur n'en a aucune. */
  workspace: OrganizationRef | null;
  organizations: OrganizationRef[];
  plan: { code: string; name: string; features: Record<string, unknown> };
  credits: Credits;
  require_email_verification: boolean;
}

export interface Plan {
  code: string;
  name: string;
  description: string;
  price_monthly_cents: number;
  price_yearly_cents: number;
  monthly_credits: number;
  seats: number;
  features: { highlights?: string[]; [k: string]: unknown };
}

export interface Pack {
  code: string;
  name: string;
  credits: number;
  price_cents: number;
}

export interface PlansResponse {
  currency: string;
  plans: Plan[];
  packs: Pack[];
  simulated: boolean;
  credit_rules: { native_page: number; scanned_page: number; table_per_page: number; accurate_multiplier: number; assistant_message: number; assistant_source: number };
}
