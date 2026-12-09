import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, CreditCard } from 'lucide-react';
import { api } from '../lib/api';
import { Badge, Button, Card, StatCard } from '../components/ui';

interface Plan {
  id: string;
  code: string;
  name: string;
  price_monthly_inr: number;
  price_yearly_inr: number;
  limits: Record<string, number>;
  features: Record<string, boolean>;
}

interface CurrentSub {
  subscription: { status: string; billing_cycle: string; provider: string };
  plan: { code: string; name: string; limits: Record<string, number> };
  usage: { tickets_created: number; ai_tokens_used: number; ai_requests_count: number };
}

export function BillingPage() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);

  const { data: plans } = useQuery({
    queryKey: ['billing-plans'],
    queryFn: () => api.get<Plan[]>('/subscriptions/plans'),
  });

  const { data: current } = useQuery({
    queryKey: ['billing-current'],
    queryFn: () => api.get<CurrentSub>('/subscriptions/current'),
  });

  const { data: payments } = useQuery({
    queryKey: ['billing-payments'],
    queryFn: () =>
      api.get<Array<{ id: string; order_id: string; amount_inr: number; status: string; created_at: string }>>(
        '/subscriptions/payments'
      ),
  });

  const switchPlan = useMutation({
    mutationFn: async (planCode: string) => {
      const order = await api.post<{
        order_id: string | null;
        activated_immediately: boolean;
        mode: string;
      }>('/subscriptions/checkout', { plan_code: planCode, billing_cycle: 'monthly' });
      if (order.activated_immediately || !order.order_id) {
        return { plan_name: planCode, mode: order.mode };
      }
      // In Razorpay sandbox mode, verify payment with simulated sandbox payment_id
      return api.post<{ plan_name: string }>('/subscriptions/verify', {
        order_id: order.order_id,
        payment_id: `pay_sbx_${Date.now()}`,
        signature: 'sandbox_verified',
      });
    },
    onSuccess: (res) => {
      setNotice(`Plan updated to ${res.plan_name} (Razorpay Sandbox Mode).`);
      queryClient.invalidateQueries({ queryKey: ['billing-current'] });
      queryClient.invalidateQueries({ queryKey: ['billing-payments'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Subscription & Billing</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Plan entitlements, monthly usage metering, and Razorpay sandbox checkout.
        </p>
      </div>

      {notice && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs font-medium text-emerald-800">
          {notice}
        </div>
      )}

      {current && (
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard
            label="Current Plan"
            value={current.plan.name}
            hint={`Status: ${current.subscription.status}`}
            icon={<CreditCard className="h-4 w-4" />}
          />
          <StatCard
            label="Monthly Tickets Used"
            value={`${current.usage.tickets_created} / ${current.plan.limits.max_monthly_tickets}`}
            hint="Resets on the 1st of each month"
          />
          <StatCard
            label="AI Tokens Consumed"
            value={current.usage.ai_tokens_used.toLocaleString()}
            hint={`Limit: ${(current.plan.limits.max_ai_tokens || 0).toLocaleString()} tokens`}
          />
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {plans?.map((p) => {
          const isCurrent = current?.plan.code === p.code;
          return (
            <Card key={p.code} className={`p-5 flex flex-col justify-between ${isCurrent ? 'border-brand-500 ring-1 ring-brand-500' : ''}`}>
              <div>
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-900">{p.name}</h2>
                  {isCurrent && <Badge tone="brand">Current</Badge>}
                </div>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  ₹{p.price_monthly_inr.toLocaleString()}
                  <span className="text-xs font-normal text-slate-500">/mo</span>
                </p>
                <ul className="mt-4 space-y-1.5 text-xs text-slate-600">
                  <li className="flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    Up to {p.limits.max_agents} agents
                  </li>
                  <li className="flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    {p.limits.max_monthly_tickets.toLocaleString()} tickets/mo
                  </li>
                  <li className="flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                    {p.limits.max_kb_docs} KB documents
                  </li>
                </ul>
              </div>
              <Button
                className="mt-5 w-full"
                size="sm"
                variant={isCurrent ? 'secondary' : 'primary'}
                disabled={isCurrent || switchPlan.isPending}
                onClick={() => switchPlan.mutate(p.code)}
              >
                {isCurrent ? 'Active Plan' : `Select ${p.name}`}
              </Button>
            </Card>
          );
        })}
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900 mb-3">Billing History</h2>
        {payments?.length ? (
          <div className="divide-y divide-slate-100 text-xs">
            {payments.map((pay) => (
              <div key={pay.id} className="py-2.5 flex items-center justify-between">
                <div>
                  <span className="font-mono text-slate-700">{pay.order_id}</span>
                  <span className="ml-3 text-slate-500">{new Date(pay.created_at).toLocaleString()}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-semibold">₹{pay.amount_inr}</span>
                  <Badge tone={pay.status === 'captured' ? 'success' : 'neutral'}>{pay.status}</Badge>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-500">No payments recorded yet.</p>
        )}
      </Card>
    </div>
  );
}
