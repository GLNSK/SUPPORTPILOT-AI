import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2, Workflow } from 'lucide-react';
import { api } from '../lib/api';
import { Badge, Button, Card, Input, Modal } from '../components/ui';

interface Rule {
  id: string;
  name: string;
  description?: string | null;
  trigger_event: string;
  conditions_json: { logic: string; rules: Array<{ field: string; operator: string; value: string }> };
  actions_json: Array<{ type: string; params: Record<string, string> }>;
  is_active: boolean;
}

interface ExecutionLog {
  id: string;
  rule_name: string;
  ticket_id: string;
  status: string;
  error_message?: string | null;
  execution_ms: number;
  created_at: string;
}

export function AutomationPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [trigger, setTrigger] = useState('ai_predicted');
  const [field, setField] = useState('predicted_category');
  const [operator, setOperator] = useState('equals');
  const [value, setValue] = useState('Payments');
  const [actionType, setActionType] = useState('assign_team');
  const [actionParam, setActionParam] = useState('Billing');

  const { data: rules } = useQuery({
    queryKey: ['automation-rules'],
    queryFn: () => api.get<Rule[]>('/automation/rules'),
  });

  const { data: executions } = useQuery({
    queryKey: ['automation-executions'],
    queryFn: () => api.get<ExecutionLog[]>('/automation/executions'),
  });

  const createRule = useMutation({
    mutationFn: () => {
      const params =
        actionType === 'assign_team'
          ? { team_name: actionParam }
          : actionType === 'set_priority'
          ? { priority: actionParam }
          : actionType === 'notify_role'
          ? { role: actionParam || 'support_manager' }
          : { tag: actionParam || 'automated' };

      return api.post('/automation/rules', {
        name,
        trigger_event: trigger,
        conditions_json: { logic: 'AND', rules: [{ field, operator, value }] },
        actions_json: [{ type: actionType, params }],
        is_active: true,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['automation-rules'] });
      setOpen(false);
      setName('');
    },
  });

  const toggleRule = useMutation({
    mutationFn: (r: Rule) => api.patch(`/automation/rules/${r.id}`, { is_active: !r.is_active }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['automation-rules'] }),
  });

  const deleteRule = useMutation({
    mutationFn: (id: string) => api.delete(`/automation/rules/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['automation-rules'] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Smart Automation Builder</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Configure deterministic IF/THEN workflows triggered by ticket events, AI predictions, and SLA checks.
          </p>
        </div>
        <Button size="sm" onClick={() => setOpen(true)}>
          <Plus className="h-4 w-4" /> New Automation Rule
        </Button>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Workflow className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-semibold text-slate-900">Active & Draft Rules ({rules?.length || 0})</h2>
          </div>
          <div className="space-y-3">
            {rules?.length ? (
              rules.map((r) => (
                <div key={r.id} className="rounded-xl border border-slate-200 p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-900">{r.name}</span>
                    <div className="flex items-center gap-2">
                      <Badge tone={r.is_active ? 'success' : 'neutral'}>
                        {r.is_active ? 'Active' : 'Paused'}
                      </Badge>
                      <Button size="sm" variant="secondary" onClick={() => toggleRule.mutate(r)}>
                        {r.is_active ? 'Pause' : 'Enable'}
                      </Button>
                      <button
                        type="button"
                        onClick={() => deleteRule.mutate(r.id)}
                        className="p-1 text-slate-400 hover:text-rose-600"
                        aria-label="Delete rule"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                  <p className="text-xs text-slate-500">
                    Trigger: <span className="font-mono text-slate-700">{r.trigger_event}</span>
                  </p>
                </div>
              ))
            ) : (
              <p className="py-8 text-center text-xs text-slate-500">No automation rules configured yet.</p>
            )}
          </div>
        </Card>

        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">Execution History & Error Logs</h2>
          <div className="divide-y divide-slate-100">
            {executions?.length ? (
              executions.slice(0, 12).map((ex) => (
                <div key={ex.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                  <div>
                    <p className="font-medium text-slate-900">{ex.rule_name}</p>
                    <p className="text-slate-500">{ex.execution_ms}ms · {new Date(ex.created_at).toLocaleString()}</p>
                    {ex.error_message && <p className="text-rose-600 mt-0.5">{ex.error_message}</p>}
                  </div>
                  <Badge tone={ex.status === 'matched_executed' ? 'success' : ex.status === 'failed' ? 'danger' : 'neutral'}>
                    {ex.status}
                  </Badge>
                </div>
              ))
            ) : (
              <p className="py-8 text-center text-xs text-slate-500">No automation executions logged yet.</p>
            )}
          </div>
        </Card>
      </div>

      <Modal open={open} onClose={() => setOpen(false)} title="Create Automation Rule">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createRule.mutate();
          }}
          className="space-y-4"
        >
          <Input label="Rule Name" required placeholder="e.g., Route Payments to Billing" value={name} onChange={(e) => setName(e.target.value)} />
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Trigger Event</label>
            <select value={trigger} onChange={(e) => setTrigger(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              <option value="ticket_created">Ticket Created</option>
              <option value="ai_predicted">AI Prediction Completed</option>
              <option value="customer_replied">Customer Replied</option>
              <option value="sla_breached">SLA Breached</option>
            </select>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Condition Field</label>
              <select value={field} onChange={(e) => setField(e.target.value)} className="w-full rounded-lg border border-slate-200 px-2 py-2 text-xs bg-white">
                <option value="predicted_category">AI Category</option>
                <option value="sentiment">Sentiment</option>
                <option value="priority">Priority</option>
                <option value="ai_confidence">AI Confidence</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Operator</label>
              <select value={operator} onChange={(e) => setOperator(e.target.value)} className="w-full rounded-lg border border-slate-200 px-2 py-2 text-xs bg-white">
                <option value="equals">Equals</option>
                <option value="lt">Less Than</option>
                <option value="contains">Contains</option>
              </select>
            </div>
            <Input label="Value" value={value} onChange={(e) => setValue(e.target.value)} required />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Action</label>
              <select value={actionType} onChange={(e) => setActionType(e.target.value)} className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs bg-white">
                <option value="assign_team">Assign to Team</option>
                <option value="notify_role">Notify Role</option>
                <option value="escalate">Escalate Ticket</option>
                <option value="flag_human_review">Flag Human Review</option>
                <option value="set_priority">Set Priority</option>
              </select>
            </div>
            <Input label="Action Parameter" value={actionParam} onChange={(e) => setActionParam(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={createRule.isPending}>Save Rule</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
