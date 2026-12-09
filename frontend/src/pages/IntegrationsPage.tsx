import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Plug } from 'lucide-react';
import { api } from '../lib/api';
import { Badge, Button, Card, Input, Modal } from '../components/ui';

interface IntegrationItem {
  id: string | null;
  type: string;
  name: string;
  status: string;
  configured: boolean;
  last_verified_at?: string | null;
}

export function IntegrationsPage() {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<IntegrationItem | null>(null);
  const [endpointOrHost, setEndpointOrHost] = useState('');
  const [generatedKey, setGeneratedKey] = useState<string | null>(null);

  const { data: integrations } = useQuery({
    queryKey: ['integrations'],
    queryFn: () => api.get<IntegrationItem[]>('/integrations'),
  });

  const saveIntegration = useMutation({
    mutationFn: (item: IntegrationItem) =>
      api.post<{ generated_api_key?: string | null }>('/integrations', {
        type: item.type,
        name: item.name,
        config: item.type === 'public_api_key' ? {} : { target: endpointOrHost },
        is_active: true,
      }),
    onSuccess: (res) => {
      if (res.generated_api_key) {
        setGeneratedKey(res.generated_api_key);
      }
      queryClient.invalidateQueries({ queryKey: ['integrations'] });
      setSelected(null);
      setEndpointOrHost('');
    },
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Integrations & API Access</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Unconfigured connectors display honest Not Configured status until verified credentials are saved.
        </p>
      </div>

      {generatedKey && (
        <Card className="p-4 border-brand-200 bg-brand-50/50">
          <div className="flex items-center gap-2 text-xs font-semibold text-brand-800">
            <KeyRound className="h-4 w-4" /> New Public API Key Generated (copy now — shown once)
          </div>
          <code className="mt-2 block text-xs font-mono bg-white border border-brand-200 rounded-lg px-3 py-2 text-slate-900">
            {generatedKey}
          </code>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {integrations?.map((item) => (
          <Card key={item.type} className="p-5 flex flex-col justify-between gap-4">
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="h-9 w-9 rounded-lg bg-slate-100 text-slate-700 flex items-center justify-center">
                  <Plug className="h-4 w-4" />
                </div>
                <Badge tone={item.configured ? 'success' : 'neutral'}>
                  {item.configured ? 'Active' : 'Not Configured'}
                </Badge>
              </div>
              <h2 className="text-sm font-semibold text-slate-900 mt-3">{item.name}</h2>
              <p className="text-xs text-slate-500 mt-1">Channel type: {item.type}</p>
            </div>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => {
                if (item.type === 'public_api_key') {
                  saveIntegration.mutate(item);
                } else {
                  setSelected(item);
                }
              }}
            >
              {item.type === 'public_api_key' ? 'Generate API Key' : item.configured ? 'Update Setup' : 'Configure'}
            </Button>
          </Card>
        ))}
      </div>

      <Modal open={!!selected} onClose={() => setSelected(null)} title={`Configure ${selected?.name || ''}`}>
        {selected && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              saveIntegration.mutate(selected);
            }}
            className="space-y-4"
          >
            <Input
              label="Server Host / Webhook URL"
              required
              placeholder="https://hooks.yourapp.com/supportpilot or smtp.mailgun.org"
              value={endpointOrHost}
              onChange={(e) => setEndpointOrHost(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setSelected(null)}>Cancel</Button>
              <Button type="submit" disabled={saveIntegration.isPending}>Save Configuration</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
