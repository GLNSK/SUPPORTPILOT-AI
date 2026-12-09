import React, { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Bot,
  Check,
  Copy,
  Paperclip,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AIPrediction, AISuggestion, TicketDetail } from '../types';
import {
  Badge,
  Button,
  Card,
  priorityTone,
  statusTone,
  Textarea,
} from '../components/ui';

export function TicketDetailPage() {
  const { ticketId } = useParams<{ ticketId: string }>();
  const queryClient = useQueryClient();
  const [replyBody, setReplyBody] = useState('');
  const [isInternalNote, setIsInternalNote] = useState(false);
  const [editableDraft, setEditableDraft] = useState('');
  const [activeSuggestionId, setActiveSuggestionId] = useState<string | null>(null);
  const [copilotAction, setCopilotAction] = useState('copilot_reply');
  const [copied, setCopied] = useState(false);

  const { data: ticket, isLoading } = useQuery({
    queryKey: ['ticket', ticketId],
    queryFn: () => api.get<TicketDetail>(`/tickets/${ticketId}`),
    enabled: !!ticketId,
  });

  const { data: insights } = useQuery({
    queryKey: ['ticket-ai', ticketId],
    queryFn: () =>
      api.get<{ latest_prediction: AIPrediction | null; suggestions: AISuggestion[] }>(
        `/ai/tickets/${ticketId}/insights`
      ),
    enabled: !!ticketId,
  });

  const { data: team } = useQuery({
    queryKey: ['team-members'],
    queryFn: () => api.get<Array<{ id: string; full_name: string; role: string }>>('/users/team'),
  });

  const latestPending = insights?.suggestions.find((s) => s.status === 'pending_review') || insights?.suggestions[0];

  useEffect(() => {
    if (latestPending && activeSuggestionId !== latestPending.id) {
      setActiveSuggestionId(latestPending.id);
      setEditableDraft(latestPending.final_text || latestPending.suggested_text);
    }
  }, [latestPending, activeSuggestionId]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['ticket', ticketId] });
    queryClient.invalidateQueries({ queryKey: ['ticket-ai', ticketId] });
  };

  const updateTicket = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.patch(`/tickets/${ticketId}`, payload),
    onSuccess: invalidate,
  });

  const assignTicket = useMutation({
    mutationFn: (memberId: string | null) =>
      api.post(`/tickets/${ticketId}/assign`, { assigned_to_member_id: memberId }),
    onSuccess: invalidate,
  });

  const escalateTicket = useMutation({
    mutationFn: () => api.post(`/tickets/${ticketId}/escalate`),
    onSuccess: invalidate,
  });

  const sendMessage = useMutation({
    mutationFn: () =>
      api.post(`/tickets/${ticketId}/messages`, {
        body: replyBody,
        is_internal_note: isInternalNote,
      }),
    onSuccess: () => {
      setReplyBody('');
      invalidate();
    },
  });

  const uploadAttachment = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return api.post(`/tickets/${ticketId}/attachments`, fd);
    },
    onSuccess: invalidate,
  });

  const runCopilot = useMutation({
    mutationFn: (action: string) =>
      api.post<{ suggestion_id: string | null; suggested_text: string }>('/ai/copilot/suggest', {
        ticket_id: ticketId,
        action,
        draft_text: editableDraft || replyBody || undefined,
      }),
    onSuccess: (res) => {
      setEditableDraft(res.suggested_text);
      if (res.suggestion_id) setActiveSuggestionId(res.suggestion_id);
      invalidate();
    },
  });

  const decideSuggestion = useMutation({
    mutationFn: (payload: { id: string; decision: string; send_as_reply: boolean }) =>
      api.post(`/ai/suggestions/${payload.id}/decision`, {
        decision: payload.decision,
        final_text: editableDraft,
        send_as_reply: payload.send_as_reply,
      }),
    onSuccess: invalidate,
  });

  if (isLoading || !ticket) {
    return <Card className="p-8 text-center text-xs text-slate-500">Loading ticket workspace...</Card>;
  }

  const pred = insights?.latest_prediction;

  return (
    <div className="grid gap-5 lg:grid-cols-3">
      {/* Left 2 cols: Ticket Conversation & Controls */}
      <div className="lg:col-span-2 space-y-5">
        <Card className="p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-xs font-mono font-semibold text-brand-700">{ticket.ticket_number}</span>
                <Badge tone={priorityTone(ticket.priority)}>{ticket.priority}</Badge>
                <Badge tone={statusTone(ticket.status)}>{ticket.status.replace('_', ' ')}</Badge>
                {ticket.is_escalated && <Badge tone="danger">Escalated</Badge>}
                {ticket.sla_breached && (
                  <Badge tone="danger">
                    <AlertTriangle className="h-3 w-3" /> SLA Breached
                  </Badge>
                )}
              </div>
              <h1 className="text-lg font-semibold text-slate-900 mt-2">{ticket.subject}</h1>
              <p className="text-xs text-slate-500 mt-1">
                From <span className="font-medium text-slate-700">{ticket.customer_name}</span> ({ticket.customer_email}) · Source: {ticket.source}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={ticket.status}
                onChange={(e) => updateTicket.mutate({ status: e.target.value })}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium bg-white"
              >
                <option value="open">Open</option>
                <option value="in_progress">In Progress</option>
                <option value="pending">Pending</option>
                <option value="resolved">Resolved</option>
                <option value="closed">Closed</option>
              </select>
              <select
                value={ticket.assigned_agent_id || ''}
                onChange={(e) => assignTicket.mutate(e.target.value || null)}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium bg-white"
              >
                <option value="">Unassigned</option>
                {team?.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.full_name}
                  </option>
                ))}
              </select>
              {!ticket.is_escalated && (
                <Button variant="danger" size="sm" onClick={() => escalateTicket.mutate()}>
                  Escalate
                </Button>
              )}
            </div>
          </div>

          {ticket.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-3">
              {ticket.tags.map((tag) => (
                <Badge key={tag} tone="neutral">#{tag}</Badge>
              ))}
            </div>
          )}
        </Card>

        {/* Thread */}
        <Card className="p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-900">Conversation History</h2>
          <div className="space-y-3">
            {ticket.messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl p-3.5 border text-sm ${
                  m.is_internal_note
                    ? 'bg-amber-50/70 border-amber-200'
                    : m.sender_type === 'customer'
                    ? 'bg-slate-50 border-slate-200'
                    : 'bg-brand-50/40 border-brand-200'
                }`}
              >
                <div className="flex items-center justify-between text-[11px] text-slate-500 mb-1.5">
                  <span className="font-semibold uppercase tracking-wide text-slate-700">
                    {m.is_internal_note ? 'Internal Note (Hidden from customer)' : m.sender_type.replace('_', ' ')}
                  </span>
                  <span>{new Date(m.created_at).toLocaleString()}</span>
                </div>
                <p className="whitespace-pre-wrap text-slate-800 text-xs leading-relaxed">{m.body}</p>
              </div>
            ))}
          </div>

          {/* Attachments */}
          <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              {ticket.attachments.map((att) => (
                <span key={att.id} className="inline-flex items-center gap-1.5 text-xs bg-slate-100 px-2.5 py-1 rounded-lg text-slate-700">
                  <Paperclip className="h-3 w-3" /> {att.original_filename}
                </span>
              ))}
            </div>
            <label className="cursor-pointer inline-flex items-center gap-1.5 text-xs font-medium text-brand-600 hover:underline">
              <Paperclip className="h-3.5 w-3.5" />
              Attach file
              <input
                type="file"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) uploadAttachment.mutate(file);
                }}
              />
            </label>
          </div>

          {/* Reply Composer */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (replyBody.trim()) sendMessage.mutate();
            }}
            className="pt-3 border-t border-slate-100 space-y-3"
          >
            <div className="flex items-center gap-4 text-xs">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  checked={!isInternalNote}
                  onChange={() => setIsInternalNote(false)}
                />
                Public Reply
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer text-amber-700 font-medium">
                <input
                  type="radio"
                  checked={isInternalNote}
                  onChange={() => setIsInternalNote(true)}
                />
                Internal Note
              </label>
            </div>
            <Textarea
              rows={4}
              placeholder={isInternalNote ? 'Write a private team note...' : 'Write a reply to the customer...'}
              value={replyBody}
              onChange={(e) => setReplyBody(e.target.value)}
            />
            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={sendMessage.isPending || !replyBody.trim()}>
                <Send className="h-3.5 w-3.5" />
                {isInternalNote ? 'Add Internal Note' : 'Send Reply'}
              </Button>
            </div>
          </form>
        </Card>
      </div>

      {/* Right Col: AI Intelligence & Human-Gated Copilot */}
      <div className="space-y-5">
        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-900">AI Triage & Explainability</h2>
            </div>
            {pred?.requires_human_review && (
              <Badge tone="warning">
                <ShieldAlert className="h-3 w-3" /> Review Required
              </Badge>
            )}
          </div>

          {pred ? (
            <div className="space-y-2.5 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-lg bg-slate-50 p-2.5">
                  <span className="text-slate-500 block">Intent / Category</span>
                  <span className="font-semibold text-slate-900">{pred.predicted_category}</span>
                </div>
                <div className="rounded-lg bg-slate-50 p-2.5">
                  <span className="text-slate-500 block">Sentiment</span>
                  <span className="font-semibold text-slate-900 capitalize">{pred.sentiment}</span>
                </div>
                <div className="rounded-lg bg-slate-50 p-2.5">
                  <span className="text-slate-500 block">Urgency / Priority</span>
                  <span className="font-semibold text-slate-900 capitalize">
                    {pred.recommended_priority} ({Math.round(pred.urgency_score * 100)}%)
                  </span>
                </div>
                <div className="rounded-lg bg-slate-50 p-2.5">
                  <span className="text-slate-500 block">Confidence</span>
                  <span className="font-semibold text-brand-700">{Math.round(pred.confidence_score * 100)}%</span>
                </div>
              </div>
              <p className="text-slate-600 leading-relaxed bg-brand-50/40 border border-brand-100 rounded-lg p-2.5">
                {pred.explanation}
              </p>
            </div>
          ) : (
            <p className="text-xs text-slate-500">No AI prediction recorded yet.</p>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Bot className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-900">AI Agent Copilot</h2>
            </div>
            <Badge tone="neutral">Human Approval Gate</Badge>
          </div>

          <div className="flex gap-2">
            <select
              value={copilotAction}
              onChange={(e) => setCopilotAction(e.target.value)}
              className="flex-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="copilot_reply">Generate Grounded Reply</option>
              <option value="rewrite">Rewrite Professionally</option>
              <option value="simplify">Simplify Technical Explanation</option>
              <option value="summarize">Summarize Conversation</option>
              <option value="detect_missing_info">Detect Missing Info</option>
              <option value="troubleshooting_steps">Suggest Troubleshooting Steps</option>
              <option value="find_duplicates">Find Duplicate Tickets</option>
              <option value="follow_up">Draft Follow-Up</option>
              <option value="translate">Translate Customer Message</option>
            </select>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => runCopilot.mutate(copilotAction)}
              disabled={runCopilot.isPending}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${runCopilot.isPending ? 'animate-spin' : ''}`} />
              Run
            </Button>
          </div>

          <Textarea
            rows={7}
            value={editableDraft}
            onChange={(e) => setEditableDraft(e.target.value)}
            placeholder="AI suggestion will appear here for your review and editing..."
          />

          {latestPending?.citations && latestPending.citations.length > 0 && (
            <div className="space-y-1">
              <p className="text-[11px] font-semibold text-slate-500 uppercase">Knowledge Citations</p>
              <div className="flex flex-wrap gap-1.5">
                {latestPending.citations.map((c, idx) => (
                  <Badge key={idx} tone="brand">
                    {c.source_title || 'KB Source'} ({Math.round((c.score || 0) * 100)}%)
                  </Badge>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-1">
            <Button
              size="sm"
              disabled={!activeSuggestionId || !editableDraft.trim() || decideSuggestion.isPending}
              onClick={() =>
                activeSuggestionId &&
                decideSuggestion.mutate({
                  id: activeSuggestionId,
                  decision:
                    editableDraft === latestPending?.suggested_text ? 'accepted' : 'edited_accepted',
                  send_as_reply: true,
                })
              }
            >
              <Check className="h-3.5 w-3.5" />
              Approve & Send Reply
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                navigator.clipboard?.writeText(editableDraft);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
            >
              <Copy className="h-3.5 w-3.5" />
              {copied ? 'Copied' : 'Copy'}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={!activeSuggestionId}
              onClick={() =>
                activeSuggestionId &&
                decideSuggestion.mutate({
                  id: activeSuggestionId,
                  decision: 'rejected',
                  send_as_reply: false,
                })
              }
            >
              <X className="h-3.5 w-3.5" />
              Reject
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
}
