export type RoleName =
  | 'super_admin'
  | 'org_owner'
  | 'support_manager'
  | 'support_agent'
  | 'customer';

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  is_platform_admin: boolean;
  is_active: boolean;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  domain?: string | null;
  status: string;
  settings_json: Record<string, unknown>;
}

export interface AuthSession {
  access_token: string;
  user: UserSummary;
  organization: OrganizationSummary | null;
  role: RoleName;
  permissions: string[];
}

export interface Ticket {
  id: string;
  organization_id: string;
  ticket_number: string;
  customer_id: string;
  category_id?: string | null;
  assigned_agent_id?: string | null;
  subject: string;
  description: string;
  status: 'open' | 'in_progress' | 'pending' | 'resolved' | 'closed';
  priority: 'low' | 'medium' | 'high' | 'critical';
  source: string;
  first_response_due_at?: string | null;
  resolution_due_at?: string | null;
  first_responded_at?: string | null;
  resolved_at?: string | null;
  reopened_count: number;
  is_escalated: boolean;
  sla_breached: boolean;
  created_at: string;
  updated_at: string;
}

export interface TicketMessage {
  id: string;
  sender_type: 'customer' | 'agent' | 'system' | 'ai_approved';
  sender_user_id?: string | null;
  body: string;
  is_internal_note: boolean;
  ai_suggestion_id?: string | null;
  created_at: string;
}

export interface TicketAttachment {
  id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  created_at: string;
}

export interface TicketDetail extends Ticket {
  customer_name: string;
  customer_email: string;
  assigned_agent_name?: string | null;
  category_name?: string | null;
  tags: string[];
  messages: TicketMessage[];
  attachments: TicketAttachment[];
  feedback_rating?: number | null;
  feedback_comment?: string | null;
}

export interface AIPrediction {
  id: string;
  model_provider: string;
  model_name: string;
  predicted_intent: string;
  predicted_category: string;
  sentiment: string;
  urgency_score: number;
  recommended_priority: string;
  confidence_score: number;
  requires_human_review: boolean;
  explanation: string;
  signals: Record<string, unknown>;
  created_at: string;
}

export interface AISuggestion {
  id: string;
  action_type: string;
  suggested_text: string;
  final_text?: string | null;
  citations: Array<{
    chunk_id?: string;
    source_type?: string;
    source_title?: string;
    score?: number;
  }>;
  confidence_score: number;
  status: 'pending_review' | 'accepted' | 'edited_accepted' | 'rejected';
  model_name: string;
  created_at: string;
}

export interface AnalyticsOverview {
  kpis: {
    total_tickets: number;
    open_tickets: number;
    resolved_tickets: number;
    avg_first_response_minutes: number;
    avg_resolution_minutes: number;
    sla_compliance_pct: number;
    csat_score: number;
    csat_responses: number;
    ai_automation_rate_pct: number;
    escalation_rate_pct: number;
    reopened_ticket_pct: number;
  };
  category_distribution: Array<{ name: string; value: number }>;
  sentiment_distribution: Array<{ name: string; value: number }>;
  daily_volume: Array<{ date: string; created: number; resolved: number }>;
  agent_workload: Array<{
    member_id: string;
    agent_name: string;
    team_name: string;
    assigned_total: number;
    open_count: number;
    resolved_count: number;
    avg_resolution_minutes: number;
  }>;
}
