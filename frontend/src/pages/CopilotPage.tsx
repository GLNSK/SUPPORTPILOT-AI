import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot, Check, ExternalLink, X } from 'lucide-react';
import { api } from '../lib/api';
import { Badge, Button, Card, EmptyState, Textarea } from '../components/ui';

interface PendingReviewItem {
  suggestion_id: string;
  ticket_id: string;
  ticket_number: string;
  ticket_subject: string;
  ticket_priority: string;
  action_type: string;
  suggested_text: string;
  confidence_score: number;
  citations: Array<{ source_title?: string; score?: number }>;
  created_at: string;
}

export function CopilotPage() {
  const queryClient = useQueryClient();
  const [edits, setEdits] = useState<Record<string, string>>({});

  const { data: items, isLoading } = useQuery({
    queryKey: ['pending-ai-reviews'],
    queryFn: () => api.get<PendingReviewItem[]>('/ai/pending-reviews'),
  });

  const decide = useMutation({
    mutationFn: (payload: { id: string; decision: string; final_text: string; send_as_reply: boolean }) =>
      api.post(`/ai/suggestions/${payload.id}/decision`, {
        decision: payload.decision,
        final_text: payload.final_text,
        send_as_reply: payload.send_as_reply,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['pending-ai-reviews'] });
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
    },
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">AI Copilot Review Queue</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Review, edit, approve, or reject AI-drafted responses before sending to customers.
        </p>
      </div>

      {isLoading ? (
        <Card className="p-8 text-center text-xs text-slate-500">Loading AI review queue...</Card>
      ) : !items?.length ? (
        <EmptyState
          icon={<Bot className="h-5 w-5" />}
          title="No pending AI suggestions"
          description="When new tickets arrive, AI drafts requiring human supervision appear here."
        />
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const draft = edits[item.suggestion_id] ?? item.suggested_text;
            return (
              <Card key={item.suggestion_id} className="p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono font-semibold text-brand-700">{item.ticket_number}</span>
                    <span className="text-sm font-semibold text-slate-900">{item.ticket_subject}</span>
                    <Badge tone="brand">{Math.round(item.confidence_score * 100)}% confidence</Badge>
                  </div>
                  <Link
                    to={`/app/tickets/${item.ticket_id}`}
                    className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
                  >
                    Open Ticket Workspace <ExternalLink className="h-3 w-3" />
                  </Link>
                </div>

                <Textarea
                  rows={5}
                  value={draft}
                  onChange={(e) => setEdits((prev) => ({ ...prev, [item.suggestion_id]: e.target.value }))}
                />

                {item.citations.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {item.citations.map((c, i) => (
                      <Badge key={i} tone="neutral">
                        Source: {c.source_title} ({Math.round((c.score || 0) * 100)}%)
                      </Badge>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    onClick={() =>
                      decide.mutate({
                        id: item.suggestion_id,
                        decision: draft === item.suggested_text ? 'accepted' : 'edited_accepted',
                        final_text: draft,
                        send_as_reply: true,
                      })
                    }
                  >
                    <Check className="h-3.5 w-3.5" />
                    Approve & Send
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      decide.mutate({
                        id: item.suggestion_id,
                        decision: 'rejected',
                        final_text: draft,
                        send_as_reply: false,
                      })
                    }
                  >
                    <X className="h-3.5 w-3.5" />
                    Reject
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
