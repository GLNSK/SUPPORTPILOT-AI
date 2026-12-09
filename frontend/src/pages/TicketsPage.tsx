import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Inbox, Plus, Search } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import type { Ticket } from '../types';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Modal,
  priorityTone,
  statusTone,
  Textarea,
} from '../components/ui';

export function TicketsPage() {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState('');
  const [priorityFilter, setPriorityFilter] = useState('');
  const [search, setSearch] = useState('');
  const [createOpen, setCreateOpen] = useState(false);

  const [subject, setSubject] = useState('');
  const [description, setDescription] = useState('');
  const [priority, setPriority] = useState<'low' | 'medium' | 'high' | 'critical'>('medium');
  const [customerEmail, setCustomerEmail] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const queryParams = new URLSearchParams();
  if (statusFilter) queryParams.set('status', statusFilter);
  if (priorityFilter) queryParams.set('priority', priorityFilter);
  if (search.trim()) queryParams.set('q', search.trim());

  const { data, isLoading } = useQuery({
    queryKey: ['tickets', statusFilter, priorityFilter, search],
    queryFn: () => api.get<{ items: Ticket[]; total: number }>(`/tickets?${queryParams.toString()}`),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.post('/tickets', {
        subject,
        description,
        priority,
        customer_email: customerEmail || undefined,
        customer_name: customerName || undefined,
        source: 'portal',
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tickets'] });
      setCreateOpen(false);
      setSubject('');
      setDescription('');
      setCustomerEmail('');
      setCustomerName('');
      setFormError(null);
    },
    onError: (err) => {
      setFormError(err instanceof ApiError ? err.message : 'Could not create ticket');
    },
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Ticket Queue</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {data?.total ?? 0} total tickets in this organization
          </p>
        </div>
        <Button size="sm" onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4" />
          New Ticket
        </Button>
      </div>

      <Card className="p-3.5 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="search"
            placeholder="Search ticket #, subject, or description..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-lg border border-slate-200 pl-9 pr-3 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm bg-white"
        >
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="in_progress">In Progress</option>
          <option value="pending">Pending</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm bg-white"
        >
          <option value="">All Priorities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
      </Card>

      {isLoading ? (
        <Card className="p-8 text-center text-xs text-slate-500">Loading tickets...</Card>
      ) : !data?.items.length ? (
        <EmptyState
          icon={<Inbox className="h-5 w-5" />}
          title="No matching tickets"
          description="Create a ticket or adjust your search filters to view customer requests."
          action={<Button size="sm" onClick={() => setCreateOpen(true)}>Create Ticket</Button>}
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th className="py-3 px-4">Ticket</th>
                  <th className="py-3 px-4">Priority</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Source</th>
                  <th className="py-3 px-4">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {data.items.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50/80 transition-colors">
                    <td className="py-3 px-4">
                      <Link to={`/app/tickets/${t.id}`} className="block">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-mono text-brand-700 font-medium">{t.ticket_number}</span>
                          <span className="font-medium text-slate-900">{t.subject}</span>
                          {t.is_escalated && <Badge tone="danger">Escalated</Badge>}
                          {t.sla_breached && (
                            <Badge tone="danger">
                              <AlertTriangle className="h-3 w-3" /> SLA
                            </Badge>
                          )}
                        </div>
                        <p className="text-xs text-slate-500 line-clamp-1 mt-0.5">{t.description}</p>
                      </Link>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={priorityTone(t.priority)}>{t.priority}</Badge>
                    </td>
                    <td className="py-3 px-4">
                      <Badge tone={statusTone(t.status)}>{t.status.replace('_', ' ')}</Badge>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-500 capitalize">{t.source}</td>
                    <td className="py-3 px-4 text-xs text-slate-500">
                      {new Date(t.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Support Ticket">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="space-y-4"
        >
          <Input
            label="Subject"
            required
            placeholder="e.g., Payment charged twice on checkout"
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          />
          <Textarea
            label="Description"
            required
            rows={4}
            placeholder="Describe the issue in detail..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="Customer Email"
              type="email"
              placeholder="customer@example.com"
              value={customerEmail}
              onChange={(e) => setCustomerEmail(e.target.value)}
            />
            <Input
              label="Customer Name"
              placeholder="Aarav Mehta"
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">Priority</label>
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value as typeof priority)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>
          {formError && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
              {formError}
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createMutation.isPending}>
              {createMutation.isPending ? 'Creating & Running AI Triage...' : 'Create Ticket'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
