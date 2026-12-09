import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Bot, CheckCircle2, Clock, Inbox, ShieldAlert } from 'lucide-react';
import { api } from '../lib/api';
import type { AnalyticsOverview, Ticket } from '../types';
import { Badge, Button, Card, priorityTone, StatCard, statusTone } from '../components/ui';

export function DashboardPage() {
  const { data: analytics } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: () => api.get<AnalyticsOverview>('/analytics/overview'),
  });

  const { data: ticketData } = useQuery({
    queryKey: ['recent-tickets'],
    queryFn: () => api.get<{ items: Ticket[]; total: number }>('/tickets?page=1&page_size=6'),
  });

  const { data: pendingAI } = useQuery({
    queryKey: ['pending-ai-reviews'],
    queryFn: () => api.get<Array<{ suggestion_id: string; ticket_number: string; ticket_subject: string; confidence_score: number; ticket_id: string }>>('/ai/pending-reviews'),
  });

  const kpis = analytics?.kpis;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Support Operations Overview</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Live metrics calculated directly from active workspace tickets and AI reviews.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link to="/app/copilot">
            <Button variant="secondary" size="sm">
              <Bot className="h-4 w-4 text-brand-600" />
              Review AI Queue ({pendingAI?.length || 0})
            </Button>
          </Link>
          <Link to="/app/tickets">
            <Button size="sm">Open Ticket Queue</Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Tickets"
          value={kpis?.total_tickets ?? 0}
          hint={`${kpis?.open_tickets ?? 0} currently active`}
          icon={<Inbox className="h-4 w-4" />}
        />
        <StatCard
          label="SLA Compliance"
          value={`${kpis?.sla_compliance_pct ?? 100}%`}
          hint={`Avg FRT: ${kpis?.avg_first_response_minutes ?? 0} mins`}
          icon={<Clock className="h-4 w-4" />}
        />
        <StatCard
          label="AI Draft Acceptance"
          value={`${kpis?.ai_automation_rate_pct ?? 0}%`}
          hint="Human-approved AI drafts"
          icon={<Bot className="h-4 w-4" />}
        />
        <StatCard
          label="Customer Satisfaction"
          value={kpis?.csat_responses ? `${kpis.csat_score}/5` : 'No ratings'}
          hint={`${kpis?.csat_responses ?? 0} feedback responses`}
          icon={<CheckCircle2 className="h-4 w-4" />}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Recent Tickets</h2>
            <Link to="/app/tickets" className="text-xs font-medium text-brand-600 hover:underline">
              View all
            </Link>
          </div>
          {ticketData?.items.length ? (
            <div className="divide-y divide-slate-100">
              {ticketData.items.map((t) => (
                <Link
                  key={t.id}
                  to={`/app/tickets/${t.id}`}
                  className="py-3 flex items-center justify-between gap-4 hover:bg-slate-50/70 -mx-2 px-2 rounded-lg transition-colors"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono text-slate-500">{t.ticket_number}</span>
                      <p className="text-sm font-medium text-slate-900 truncate">{t.subject}</p>
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5 truncate">{t.description}</p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {t.sla_breached && (
                      <Badge tone="danger">
                        <AlertTriangle className="h-3 w-3" /> SLA
                      </Badge>
                    )}
                    <Badge tone={priorityTone(t.priority)}>{t.priority}</Badge>
                    <Badge tone={statusTone(t.status)}>{t.status.replace('_', ' ')}</Badge>
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <p className="py-10 text-center text-xs text-slate-500">
              No tickets yet. Create a ticket or open the Customer Portal to submit one.
            </p>
          )}
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-slate-900">Pending AI Drafts</h2>
            <ShieldAlert className="h-4 w-4 text-brand-600" />
          </div>
          {pendingAI?.length ? (
            <div className="space-y-3">
              {pendingAI.slice(0, 5).map((item) => (
                <Link
                  key={item.suggestion_id}
                  to={`/app/tickets/${item.ticket_id}`}
                  className="block rounded-lg border border-slate-200/80 p-3 hover:border-brand-300 transition-colors"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono font-medium text-brand-700">{item.ticket_number}</span>
                    <Badge tone="brand">{Math.round(item.confidence_score * 100)}% conf</Badge>
                  </div>
                  <p className="text-xs font-medium text-slate-900 mt-1 truncate">{item.ticket_subject}</p>
                </Link>
              ))}
            </div>
          ) : (
            <p className="py-10 text-center text-xs text-slate-500">
              All AI suggestions have been reviewed.
            </p>
          )}
        </Card>
      </div>
    </div>
  );
}
