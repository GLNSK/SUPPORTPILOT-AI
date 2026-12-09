import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Activity, Building2, Cpu } from 'lucide-react';
import { api } from '../lib/api';
import { Badge, Button, Card, Input, StatCard, statusTone } from '../components/ui';

export function SuperAdminPage() {
  const queryClient = useQueryClient();

  const { data: health } = useQuery({
    queryKey: ['admin-health'],
    queryFn: () =>
      api.get<{
        database: string;
        total_organizations: number;
        total_tickets_platform: number;
        total_ai_tokens_used: number;
      }>('/admin/health'),
  });

  const { data: orgs } = useQuery({
    queryKey: ['admin-orgs'],
    queryFn: () =>
      api.get<Array<{ id: string; name: string; slug: string; status: string; plan: string; member_count: number; ticket_count: number }>>(
        '/admin/organizations'
      ),
  });

  const { data: aiCfg } = useQuery({
    queryKey: ['admin-ai-config'],
    queryFn: () =>
      api.get<{ llm_provider: string; llm_model: string; ai_confidence_threshold: number; api_key_configured: boolean }>(
        '/admin/ai-config'
      ),
  });

  const [provider, setProvider] = useState(aiCfg?.llm_provider || 'deterministic');
  const [model, setModel] = useState(aiCfg?.llm_model || 'gemini-2.5-flash');

  const toggleOrg = useMutation({
    mutationFn: (o: { id: string; status: string }) =>
      api.patch(`/admin/organizations/${o.id}/status`, {
        status: o.status === 'active' ? 'suspended' : 'active',
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin-orgs'] }),
  });

  const saveAi = useMutation({
    mutationFn: () =>
      api.patch('/admin/ai-config', {
        llm_provider: provider,
        llm_model: model,
        ai_confidence_threshold: aiCfg?.ai_confidence_threshold || 0.7,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin-ai-config'] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Platform Super Admin Console</h1>
        <p className="text-xs text-slate-500 mt-0.5">Global organization governance, system health, and AI provider defaults.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label="System Database"
          value={health?.database?.toUpperCase() || 'CHECKING'}
          icon={<Activity className="h-4 w-4" />}
        />
        <StatCard
          label="Registered Organizations"
          value={health?.total_organizations ?? 0}
          hint={`${health?.total_tickets_platform ?? 0} platform tickets`}
          icon={<Building2 className="h-4 w-4" />}
        />
        <StatCard
          label="Platform AI Tokens"
          value={(health?.total_ai_tokens_used ?? 0).toLocaleString()}
          hint={`API Key: ${aiCfg?.api_key_configured ? 'Configured' : 'Fallback Mode'}`}
          icon={<Cpu className="h-4 w-4" />}
        />
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900 mb-3">Registered Organizations</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-100 text-slate-500 uppercase">
                <th className="py-2.5 px-3">Organization</th>
                <th className="py-2.5 px-3">Plan</th>
                <th className="py-2.5 px-3">Members</th>
                <th className="py-2.5 px-3">Tickets</th>
                <th className="py-2.5 px-3">Status</th>
                <th className="py-2.5 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {orgs?.map((o) => (
                <tr key={o.id}>
                  <td className="py-2.5 px-3">
                    <p className="font-semibold text-slate-900">{o.name}</p>
                    <p className="text-slate-500">{o.slug}</p>
                  </td>
                  <td className="py-2.5 px-3"><Badge tone="brand">{o.plan}</Badge></td>
                  <td className="py-2.5 px-3">{o.member_count}</td>
                  <td className="py-2.5 px-3">{o.ticket_count}</td>
                  <td className="py-2.5 px-3"><Badge tone={statusTone(o.status)}>{o.status}</Badge></td>
                  <td className="py-2.5 px-3 text-right">
                    <Button size="sm" variant="secondary" onClick={() => toggleOrg.mutate(o)}>
                      {o.status === 'active' ? 'Suspend' : 'Activate'}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="p-5 max-w-xl space-y-3">
        <h2 className="text-sm font-semibold text-slate-900">Global AI Provider Configuration</h2>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Provider</label>
            <select value={provider} onChange={(e) => setProvider(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              <option value="deterministic">Deterministic Grounded Fallback</option>
              <option value="gemini">Google Gemini (Flash)</option>
              <option value="openai">OpenAI-Compatible</option>
              <option value="ollama">Local Ollama</option>
            </select>
          </div>
          <Input label="Default Model" value={model} onChange={(e) => setModel(e.target.value)} />
        </div>
        <Button size="sm" onClick={() => saveAi.mutate()}>Save AI Config</Button>
      </Card>
    </div>
  );
}
