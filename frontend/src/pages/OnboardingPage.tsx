import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle2, Sparkles } from 'lucide-react';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Button, Card, Input } from '../components/ui';

export function OnboardingPage() {
  const { organization, refreshMe } = useAuth();
  const navigate = useNavigate();
  const [aiTone, setAiTone] = useState(
    String(organization?.settings_json?.ai_tone || 'professional, empathetic, and concise')
  );
  const [threshold, setThreshold] = useState(
    String(organization?.settings_json?.ai_confidence_threshold || '0.70')
  );
  const [saving, setSaving] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.patch('/organizations/current', {
        settings_json: {
          ai_tone: aiTone,
          ai_confidence_threshold: Number(threshold) || 0.7,
        },
      });
      await refreshMe();
      navigate('/app');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-surface-bg flex items-center justify-center p-4">
      <Card className="w-full max-w-xl p-7">
        <div className="flex items-center gap-2.5 mb-2">
          <div className="h-8 w-8 rounded-lg bg-brand-600 text-white flex items-center justify-center">
            <Sparkles className="h-4 w-4" />
          </div>
          <h1 className="text-lg font-semibold text-slate-900">
            Configure {organization?.name || 'your workspace'}
          </h1>
        </div>
        <p className="text-xs text-slate-500 mb-6">
          Default categories and SLA policies have been provisioned. Set your AI Copilot tone and human-review threshold.
        </p>

        <div className="grid grid-cols-3 gap-3 mb-6">
          {['Categories Seeded', 'SLA Policies Ready', 'Free Plan Active'].map((step) => (
            <div key={step} className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-2 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
              <span className="text-xs font-medium text-emerald-800">{step}</span>
            </div>
          ))}
        </div>

        <form onSubmit={handleSave} className="space-y-4">
          <Input
            label="Organization AI Response Tone"
            value={aiTone}
            onChange={(e) => setAiTone(e.target.value)}
            required
          />
          <Input
            label="AI Confidence Threshold for Human Review (0.10 – 0.95)"
            type="number"
            min="0.1"
            max="0.95"
            step="0.05"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
            required
          />

          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="secondary" onClick={() => navigate('/app')}>
              Skip for now
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? 'Saving...' : 'Save & Launch Workspace'}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
