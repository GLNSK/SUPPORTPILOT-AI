import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Bot,
  CheckCircle2,
  Lock,
  ShieldCheck,
  Sparkles,
  Workflow,
} from 'lucide-react';
import { Button, Card } from '../components/ui';

export function LandingPage() {
  return (
    <div className="min-h-screen bg-surface-bg text-slate-900">
      <header className="border-b border-slate-200/80 bg-white/90 backdrop-blur sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-brand-600 text-white flex items-center justify-center">
              <Sparkles className="h-4 w-4" />
            </div>
            <span className="font-semibold tracking-tight text-slate-900">SupportPilot AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/portal" className="text-sm font-medium text-slate-600 hover:text-slate-900 hidden sm:inline">
              Customer Portal
            </Link>
            <Link to="/login">
              <Button variant="secondary" size="sm">Sign in</Button>
            </Link>
            <Link to="/register">
              <Button size="sm">Start Free Trial</Button>
            </Link>
          </div>
        </div>
      </header>

      <main>
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-16 pb-14 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-brand-50 border border-brand-200 text-brand-700 text-xs font-medium mb-6">
            <ShieldCheck className="h-3.5 w-3.5" />
            Human-in-the-Loop Multi-Tenant Support Intelligence
          </div>
          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-slate-900 max-w-3xl mx-auto leading-tight">
            Intelligent customer support built for speed, accuracy, and human control.
          </h1>
          <p className="mt-5 text-base sm:text-lg text-slate-600 max-w-2xl mx-auto">
            SupportPilot AI automates ticket triage, sentiment and urgency separation, and pgvector knowledge retrieval — while requiring human approval before any reply or refund is sent.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link to="/register">
              <Button size="lg">
                Create Organization Workspace
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to="/portal">
              <Button variant="secondary" size="lg">Open Customer Portal</Button>
            </Link>
          </div>
        </section>

        <section className="max-w-6xl mx-auto px-4 sm:px-6 pb-16 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[
            {
              icon: <Bot className="h-5 w-5 text-brand-600" />,
              title: 'Explainable AI Triage & Copilot',
              desc: 'Detects intent, sentiment, and independent operational urgency. Drafts grounded replies with confidence scores and citations.',
            },
            {
              icon: <BookOpen className="h-5 w-5 text-brand-600" />,
              title: 'Tenant-Isolated RAG Knowledge Base',
              desc: 'Ingest PDF, DOCX, TXT, and Markdown guides into pgvector with strict per-organization isolation.',
            },
            {
              icon: <Workflow className="h-5 w-5 text-brand-600" />,
              title: 'Deterministic Automation Rules',
              desc: 'Route payment tickets, escalate SLA breaches, and flag low-confidence predictions for human review.',
            },
            {
              icon: <BarChart3 className="h-5 w-5 text-brand-600" />,
              title: 'Real-Time Grounded Analytics',
              desc: 'Track FRT, resolution time, SLA compliance, CSAT, and AI acceptance rates from live database records.',
            },
            {
              icon: <Lock className="h-5 w-5 text-brand-600" />,
              title: 'Security & RBAC by Design',
              desc: 'Argon2 hashing, JWT refresh rotation, prompt-injection delimiters, magic-byte upload checks, and audit logs.',
            },
            {
              icon: <CheckCircle2 className="h-5 w-5 text-brand-600" />,
              title: 'SaaS Plans & Razorpay Billing',
              desc: 'Enforces seat, ticket, and AI usage entitlements across Free, Starter, Pro, and Business tiers.',
            },
          ].map((f) => (
            <Card key={f.title} className="p-6">
              <div className="h-10 w-10 rounded-xl bg-brand-50 border border-brand-100 flex items-center justify-center mb-4">
                {f.icon}
              </div>
              <h2 className="text-sm font-semibold text-slate-900">{f.title}</h2>
              <p className="mt-2 text-xs leading-relaxed text-slate-600">{f.desc}</p>
            </Card>
          ))}
        </section>
      </main>
    </div>
  );
}
