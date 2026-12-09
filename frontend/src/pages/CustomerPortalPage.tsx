import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, LogOut, Plus, RotateCcw, Search, Sparkles, Star } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import type { AuthSession, Ticket, TicketDetail } from '../types';
import { Badge, Button, Card, Input, Modal, priorityTone, statusTone, Textarea } from '../components/ui';

export function CustomerPortalPage() {
  const { user, organization, setSession, logout } = useAuth();
  const queryClient = useQueryClient();

  // Portal Auth state when unauthenticated
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [orgSlug, setOrgSlug] = useState(organization?.slug || '');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);

  const [newOpen, setNewOpen] = useState(false);
  const [subject, setSubject] = useState('');
  const [description, setDescription] = useState('');
  const [selectedTicketId, setSelectedTicketId] = useState<string | null>(null);
  const [replyText, setReplyText] = useState('');
  const [kbQuery, setKbQuery] = useState('');
  const [kbHits, setKbHits] = useState<Array<{ source_title: string; content: string }>>([]);

  const { data: myTickets } = useQuery({
    queryKey: ['portal-tickets'],
    queryFn: () => api.get<{ items: Ticket[] }>('/tickets'),
    enabled: !!user,
  });

  const { data: selectedTicket } = useQuery({
    queryKey: ['portal-ticket', selectedTicketId],
    queryFn: () => api.get<TicketDetail>(`/tickets/${selectedTicketId}`),
    enabled: !!selectedTicketId && !!user,
  });

  const createTicket = useMutation({
    mutationFn: () => api.post<TicketDetail>('/tickets', { subject, description, priority: 'medium', source: 'portal' }),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['portal-tickets'] });
      setNewOpen(false);
      setSubject('');
      setDescription('');
      setSelectedTicketId(t.id);
    },
  });

  const sendReply = useMutation({
    mutationFn: () =>
      api.post(`/tickets/${selectedTicketId}/messages`, { body: replyText, is_internal_note: false }),
    onSuccess: () => {
      setReplyText('');
      queryClient.invalidateQueries({ queryKey: ['portal-ticket', selectedTicketId] });
    },
  });

  const reopenTicket = useMutation({
    mutationFn: () => api.post(`/tickets/${selectedTicketId}/reopen`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['portal-ticket', selectedTicketId] });
      queryClient.invalidateQueries({ queryKey: ['portal-tickets'] });
    },
  });

  const submitRating = useMutation({
    mutationFn: (rating: number) => api.post(`/tickets/${selectedTicketId}/feedback`, { rating }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['portal-ticket', selectedTicketId] }),
  });

  const handlePortalAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    try {
      const endpoint = authMode === 'login' ? '/auth/login' : '/auth/portal/register';
      const body =
        authMode === 'login'
          ? { email, password, organization_slug: orgSlug || null }
          : { organization_slug: orgSlug, full_name: fullName, email, password };
      const session = await api.post<AuthSession>(endpoint, body);
      setSession(session);
    } catch (err) {
      setAuthError(err instanceof ApiError ? err.message : 'Authentication failed');
    }
  };

  if (!user) {
    return (
      <div className="min-h-screen bg-surface-bg flex items-center justify-center p-4">
        <Card className="w-full max-w-md p-7 space-y-5">
          <div className="flex items-center gap-2">
            <div className="h-8 w-8 rounded-lg bg-brand-600 text-white flex items-center justify-center">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-semibold text-slate-900">Customer Support Portal</h1>
              <p className="text-xs text-slate-500">Submit requests and track resolutions</p>
            </div>
          </div>

          <div className="flex rounded-lg bg-slate-100 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setAuthMode('login')}
              className={`flex-1 py-1.5 rounded-md ${authMode === 'login' ? 'bg-white shadow-sm text-slate-900' : 'text-slate-600'}`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setAuthMode('register')}
              className={`flex-1 py-1.5 rounded-md ${authMode === 'register' ? 'bg-white shadow-sm text-slate-900' : 'text-slate-600'}`}
            >
              Register
            </button>
          </div>

          <form onSubmit={handlePortalAuth} className="space-y-3.5">
            <Input
              label="Organization Slug"
              required
              placeholder="acme-commerce"
              value={orgSlug}
              onChange={(e) => setOrgSlug(e.target.value)}
            />
            {authMode === 'register' && (
              <Input label="Full Name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            )}
            <Input label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input label="Password" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
            {authError && <p className="text-xs text-rose-600">{authError}</p>}
            <Button type="submit" className="w-full">
              {authMode === 'login' ? 'Sign in to Portal' : 'Create Customer Account'}
            </Button>
          </form>

          <div className="text-center text-xs text-slate-500">
            <Link to="/" className="hover:underline">Back to Home</Link>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface-bg">
      <header className="bg-white border-b border-slate-200 px-4 lg:px-8 h-14 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="h-7 w-7 rounded-lg bg-brand-600 text-white flex items-center justify-center">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <span className="text-sm font-semibold text-slate-900">{organization?.name || 'Support'} Help Center</span>
        </div>
        <div className="flex items-center gap-3">
          <Button size="sm" onClick={() => setNewOpen(true)}>
            <Plus className="h-4 w-4" /> Submit Ticket
          </Button>
          <button
            type="button"
            onClick={logout}
            className="p-2 text-slate-500 hover:text-slate-900 rounded-lg hover:bg-slate-100"
            title="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </header>

      <main className="max-w-6xl mx-auto p-4 lg:p-6 space-y-6">
        {/* Help Article Search */}
        <Card className="p-5 space-y-3">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!kbQuery.trim()) return;
              const res = await api.post<{ results: typeof kbHits }>('/knowledge/search', { query: kbQuery, top_k: 4 });
              setKbHits(res.results);
            }}
            className="flex gap-2"
          >
            <div className="relative flex-1">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="search"
                placeholder="Search help articles before creating a ticket..."
                value={kbQuery}
                onChange={(e) => setKbQuery(e.target.value)}
                className="w-full rounded-lg border border-slate-200 pl-9 pr-3 py-2 text-sm"
              />
            </div>
            <Button type="submit" variant="secondary" size="sm">
              <BookOpen className="h-4 w-4" /> Search Help
            </Button>
          </form>
          {kbHits.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-2">
              {kbHits.map((h, i) => (
                <div key={i} className="rounded-lg border border-slate-200 p-3 text-xs bg-slate-50">
                  <p className="font-semibold text-slate-900">{h.source_title}</p>
                  <p className="text-slate-600 mt-1 line-clamp-3">{h.content}</p>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="grid gap-5 lg:grid-cols-3">
          <Card className="p-4 space-y-2">
            <h2 className="text-sm font-semibold text-slate-900 px-1">Your Tickets ({myTickets?.items.length || 0})</h2>
            <div className="divide-y divide-slate-100">
              {myTickets?.items.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedTicketId(t.id)}
                  className={`w-full text-left p-2.5 rounded-lg transition-colors ${
                    selectedTicketId === t.id ? 'bg-brand-50' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono text-brand-700">{t.ticket_number}</span>
                    <Badge tone={statusTone(t.status)}>{t.status.replace('_', ' ')}</Badge>
                  </div>
                  <p className="text-xs font-medium text-slate-900 mt-1 truncate">{t.subject}</p>
                </button>
              ))}
            </div>
          </Card>

          <Card className="lg:col-span-2 p-5">
            {selectedTicket ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono text-brand-700">{selectedTicket.ticket_number}</span>
                      <Badge tone={priorityTone(selectedTicket.priority)}>{selectedTicket.priority}</Badge>
                      <Badge tone={statusTone(selectedTicket.status)}>{selectedTicket.status.replace('_', ' ')}</Badge>
                    </div>
                    <h2 className="text-base font-semibold text-slate-900 mt-1">{selectedTicket.subject}</h2>
                  </div>
                  {['resolved', 'closed'].includes(selectedTicket.status) && (
                    <Button size="sm" variant="secondary" onClick={() => reopenTicket.mutate()}>
                      <RotateCcw className="h-3.5 w-3.5" /> Reopen Ticket
                    </Button>
                  )}
                </div>

                <div className="space-y-2.5 max-h-80 overflow-y-auto">
                  {selectedTicket.messages.map((m) => (
                    <div key={m.id} className="rounded-lg border border-slate-200 p-3 text-xs bg-slate-50/70">
                      <div className="flex justify-between text-slate-500 mb-1">
                        <span className="font-semibold uppercase">{m.sender_type === 'customer' ? 'You' : 'Support Team'}</span>
                        <span>{new Date(m.created_at).toLocaleString()}</span>
                      </div>
                      <p className="text-slate-800 whitespace-pre-wrap">{m.body}</p>
                    </div>
                  ))}
                </div>

                {['resolved', 'closed'].includes(selectedTicket.status) && (
                  <div className="rounded-xl bg-brand-50/60 border border-brand-100 p-3 flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-800">
                      {selectedTicket.feedback_rating
                        ? `Thank you for rating us ${selectedTicket.feedback_rating}/5!`
                        : 'How was your support experience?'}
                    </span>
                    <div className="flex gap-1">
                      {[1, 2, 3, 4, 5].map((star) => (
                        <button
                          key={star}
                          type="button"
                          onClick={() => submitRating.mutate(star)}
                          className={`p-1 rounded ${
                            (selectedTicket.feedback_rating || 0) >= star ? 'text-amber-500' : 'text-slate-300 hover:text-amber-400'
                          }`}
                        >
                          <Star className="h-4 w-4 fill-current" />
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (replyText.trim()) sendReply.mutate();
                  }}
                  className="space-y-2 pt-2 border-t border-slate-100"
                >
                  <Textarea
                    rows={3}
                    placeholder="Write a reply..."
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                  />
                  <div className="flex justify-end">
                    <Button type="submit" size="sm" disabled={!replyText.trim()}>Send Reply</Button>
                  </div>
                </form>
              </div>
            ) : (
              <p className="py-12 text-center text-xs text-slate-500">
                Select a ticket on the left or submit a new support request.
              </p>
            )}
          </Card>
        </div>
      </main>

      <Modal open={newOpen} onClose={() => setNewOpen(false)} title="Submit Support Request">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createTicket.mutate();
          }}
          className="space-y-4"
        >
          <Input label="Subject" required value={subject} onChange={(e) => setSubject(e.target.value)} />
          <Textarea label="How can we help?" required rows={4} value={description} onChange={(e) => setDescription(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setNewOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={createTicket.isPending}>Submit Request</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
