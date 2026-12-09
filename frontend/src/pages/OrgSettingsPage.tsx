import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Button, Card, Input } from '../components/ui';

export function OrgSettingsPage() {
  const { organization, refreshMe } = useAuth();
  const queryClient = useQueryClient();

  const [name, setName] = useState(organization?.name || '');
  const [domain, setDomain] = useState(organization?.domain || '');
  const [aiTone, setAiTone] = useState(
    String(organization?.settings_json?.ai_tone || 'professional, empathetic, and concise')
  );
  const [threshold, setThreshold] = useState(
    String(organization?.settings_json?.ai_confidence_threshold || '0.70')
  );
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const { data: slaPolicies } = useQuery({
    queryKey: ['sla-policies'],
    queryFn: () =>
      api.get<Array<{ id: string; name: string; priority: string; first_response_minutes: number; resolution_minutes: number }>>(
        '/organizations/sla-policies'
      ),
  });

  const updateOrg = useMutation({
    mutationFn: () =>
      api.patch('/organizations/current', {
        name,
        domain: domain || null,
        settings_json: {
          ai_tone: aiTone,
          ai_confidence_threshold: Number(threshold) || 0.7,
        },
      }),
    onSuccess: async () => {
      await refreshMe();
      setSavedMsg('Organization settings saved.');
      setTimeout(() => setSavedMsg(null), 2500);
    },
  });

  const updateSla = useMutation({
    mutationFn: (policy: { name: string; priority: string; first_response_minutes: number; resolution_minutes: number }) =>
      api.post('/organizations/sla-policies', { ...policy, is_active: true }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['sla-policies'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Organization Settings</h1>
        <p className="text-xs text-slate-500 mt-0.5">Configure workspace identity, AI tone, and SLA deadlines.</p>
      </div>

      <Card className="p-5 max-w-2xl">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateOrg.mutate();
          }}
          className="space-y-4"
        >
          <Input label="Organization Name" required value={name} onChange={(e) => setName(e.target.value)} />
          <Input label="Custom Domain (optional)" placeholder="support.company.com" value={domain} onChange={(e) => setDomain(e.target.value)} />
          <Input label="AI Copilot Tone" required value={aiTone} onChange={(e) => setAiTone(e.target.value)} />
          <Input
            label="AI Human-Review Confidence Threshold"
            type="number"
            min="0.1"
            max="0.95"
            step="0.05"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
          />
          {savedMsg && <p className="text-xs font-medium text-emerald-700">{savedMsg}</p>}
          <Button type="submit" size="sm" disabled={updateOrg.isPending}>
            Save Settings
          </Button>
        </form>
      </Card>

      <Card className="p-5 max-w-2xl">
        <h2 className="text-sm font-semibold text-slate-900 mb-3">Active SLA Policies</h2>
        <div className="divide-y divide-slate-100 text-xs">
          {slaPolicies?.map((p) => (
            <div key={p.id} className="py-2.5 flex items-center justify-between gap-3">
              <div>
                <span className="font-semibold text-slate-900 capitalize">{p.priority} Priority</span>
                <p className="text-slate-500">
                  First response: {p.first_response_minutes}m · Resolution: {p.resolution_minutes}m
                </p>
              </div>
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  updateSla.mutate({
                    name: p.name,
                    priority: p.priority,
                    first_response_minutes: Math.max(5, p.first_response_minutes - 5),
                    resolution_minutes: p.resolution_minutes,
                  })
                }
              >
                Tighten FRT (-5m)
              </Button>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
