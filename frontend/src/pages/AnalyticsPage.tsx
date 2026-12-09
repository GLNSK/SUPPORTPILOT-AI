import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../lib/api';
import type { AnalyticsOverview } from '../types';
import { Button, Card, StatCard } from '../components/ui';

const COLORS = ['#7C3AED', '#0EA5E9', '#10B981', '#F59E0B', '#EF4444', '#64748B'];

export function AnalyticsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: () => api.get<AnalyticsOverview>('/analytics/overview'),
  });

  const handleExportCsv = async () => {
    const csv = await api.get<string>('/analytics/export');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'supportpilot-tickets-report.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  if (isLoading || !data) {
    return <Card className="p-8 text-center text-xs text-slate-500">Computing live analytics...</Card>;
  }

  const k = data.kpis;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Support & AI Analytics</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Every KPI and distribution below is computed live from actual database records.
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={handleExportCsv}>
          <Download className="h-4 w-4" /> Export CSV Report
        </Button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Avg First Response" value={`${k.avg_first_response_minutes} min`} hint={`SLA compliance: ${k.sla_compliance_pct}%`} />
        <StatCard label="Avg Resolution Time" value={`${k.avg_resolution_minutes} min`} hint={`${k.resolved_tickets} resolved`} />
        <StatCard label="Escalation Rate" value={`${k.escalation_rate_pct}%`} hint={`Reopen rate: ${k.reopened_ticket_pct}%`} />
        <StatCard label="AI Acceptance Rate" value={`${k.ai_automation_rate_pct}%`} hint={`CSAT: ${k.csat_responses ? `${k.csat_score}/5` : 'N/A'}`} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-4">Daily Ticket Volume</h2>
          <div className="h-64">
            {data.daily_volume.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.daily_volume}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="created" name="Created" fill="#7C3AED" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="resolved" name="Resolved" fill="#10B981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p className="h-full flex items-center justify-center text-xs text-slate-500">No ticket volume data yet.</p>
            )}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-4">Category & Sentiment Distribution</h2>
          <div className="grid grid-cols-2 gap-4 h-64">
            <div>
              <p className="text-xs font-medium text-slate-500 mb-1">Categories</p>
              {data.category_distribution.length ? (
                <ResponsiveContainer width="100%" height="90%">
                  <PieChart>
                    <Pie data={data.category_distribution} dataKey="value" nameKey="name" innerRadius={35} outerRadius={65}>
                      {data.category_distribution.map((_, idx) => (
                        <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-xs text-slate-400 mt-10">No data</p>
              )}
            </div>
            <div>
              <p className="text-xs font-medium text-slate-500 mb-1">Sentiments</p>
              {data.sentiment_distribution.length ? (
                <ResponsiveContainer width="100%" height="90%">
                  <PieChart>
                    <Pie data={data.sentiment_distribution} dataKey="value" nameKey="name" innerRadius={35} outerRadius={65}>
                      {data.sentiment_distribution.map((_, idx) => (
                        <Cell key={idx} fill={COLORS[(idx + 2) % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-xs text-slate-400 mt-10">No data</p>
              )}
            </div>
          </div>
        </Card>
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900 mb-3">Agent Workload & Performance</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 text-slate-500 uppercase">
                <th className="py-2.5 px-3">Agent</th>
                <th className="py-2.5 px-3">Team</th>
                <th className="py-2.5 px-3">Assigned</th>
                <th className="py-2.5 px-3">Open</th>
                <th className="py-2.5 px-3">Resolved</th>
                <th className="py-2.5 px-3">Avg Resolution</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.agent_workload.map((a) => (
                <tr key={a.member_id}>
                  <td className="py-2.5 px-3 font-medium text-slate-900">{a.agent_name}</td>
                  <td className="py-2.5 px-3 text-slate-500">{a.team_name}</td>
                  <td className="py-2.5 px-3">{a.assigned_total}</td>
                  <td className="py-2.5 px-3">{a.open_count}</td>
                  <td className="py-2.5 px-3">{a.resolved_count}</td>
                  <td className="py-2.5 px-3">{a.avg_resolution_minutes} min</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
