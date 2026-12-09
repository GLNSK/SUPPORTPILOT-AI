import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Sparkles } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import type { AuthSession } from '../types';
import { Button, Card, Input } from '../components/ui';

export function LoginPage() {
  const { setSession } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [orgSlug, setOrgSlug] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.post<AuthSession>('/auth/login', {
        email,
        password,
        organization_slug: orgSlug.trim() || null,
      });
      setSession(res);
      if (res.role === 'super_admin') navigate('/admin');
      else if (res.role === 'customer') navigate('/portal');
      else navigate('/app');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sign-in failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-surface-bg flex items-center justify-center p-4">
      <Card className="w-full max-w-md p-7">
        <div className="flex items-center gap-2.5 mb-6">
          <div className="h-8 w-8 rounded-lg bg-brand-600 text-white flex items-center justify-center">
            <Sparkles className="h-4 w-4" />
          </div>
          <span className="text-base font-semibold text-slate-900">Sign in to SupportPilot AI</span>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Email address"
            type="email"
            required
            placeholder="you@company.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Input
            label="Password"
            type="password"
            required
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <Input
            label="Organization slug (optional)"
            placeholder="acme-support"
            value={orgSlug}
            onChange={(e) => setOrgSlug(e.target.value)}
          />

          {error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? 'Signing in...' : 'Sign in'}
          </Button>
        </form>

        <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-600">
          <Link to="/register" className="text-brand-600 hover:underline font-medium">
            Create organization workspace
          </Link>
          <Link to="/portal" className="hover:text-slate-900">
            Customer Portal
          </Link>
        </div>
      </Card>
    </div>
  );
}

export function RegisterPage() {
  const { setSession } = useAuth();
  const navigate = useNavigate();
  const [organizationName, setOrganizationName] = useState('');
  const [organizationSlug, setOrganizationSlug] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleNameChange = (val: string) => {
    setOrganizationName(val);
    setOrganizationSlug(
      val
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-|-$/g, '')
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.post<AuthSession>('/auth/register', {
        organization_name: organizationName,
        organization_slug: organizationSlug,
        full_name: fullName,
        email,
        password,
      });
      setSession(res);
      navigate('/onboarding');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Registration failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-surface-bg flex items-center justify-center p-4">
      <Card className="w-full max-w-md p-7">
        <div className="flex items-center gap-2.5 mb-2">
          <div className="h-8 w-8 rounded-lg bg-brand-600 text-white flex items-center justify-center">
            <Sparkles className="h-4 w-4" />
          </div>
          <span className="text-base font-semibold text-slate-900">Create your SupportPilot workspace</span>
        </div>
        <p className="text-xs text-slate-500 mb-6">
          Starts on the Free plan with full ticket lifecycle, AI triage, and tenant-isolated Knowledge Base.
        </p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Organization Name"
            required
            placeholder="Acme Commerce"
            value={organizationName}
            onChange={(e) => handleNameChange(e.target.value)}
          />
          <Input
            label="Workspace Slug (for Customer Portal URL)"
            required
            pattern="^[a-z0-9-]+$"
            placeholder="acme-commerce"
            value={organizationSlug}
            onChange={(e) => setOrganizationSlug(e.target.value)}
          />
          <Input
            label="Your Full Name"
            required
            placeholder="Priya Sharma"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
          />
          <Input
            label="Work Email"
            type="email"
            required
            placeholder="priya@acmecommerce.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Input
            label="Password (min 8 chars)"
            type="password"
            minLength={8}
            required
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />

          {error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          <Button type="submit" className="w-full" disabled={submitting}>
            {submitting ? 'Creating workspace...' : 'Create Workspace'}
          </Button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-600">
          Already have an account?{' '}
          <Link to="/login" className="text-brand-600 font-medium hover:underline">
            Sign in
          </Link>
        </p>
      </Card>
    </div>
  );
}
