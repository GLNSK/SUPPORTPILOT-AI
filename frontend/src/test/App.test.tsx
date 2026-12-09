import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '../lib/auth';
import { LandingPage } from '../pages/LandingPage';
import { LoginPage } from '../pages/AuthPages';
import { Badge, StatCard } from '../components/ui';

describe('SupportPilot AI Frontend Components', () => {
  it('renders LandingPage hero and human-in-the-loop messaging', () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getAllByText(/SupportPilot AI/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Human-in-the-Loop/i)).toBeInTheDocument();
    expect(screen.getByText(/Create Organization Workspace/i)).toBeInTheDocument();
  });

  it('renders LoginPage form fields cleanly', () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <LoginPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );
    expect(screen.getByLabelText(/Email address/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/i)).toBeInTheDocument();
  });

  it('renders StatCard and Badge primitives', () => {
    render(
      <div>
        <StatCard label="SLA Compliance" value="98.5%" hint="Last 30 days" />
        <Badge tone="brand">Pending Review</Badge>
      </div>
    );
    expect(screen.getByText('SLA Compliance')).toBeInTheDocument();
    expect(screen.getByText('98.5%')).toBeInTheDocument();
    expect(screen.getByText('Pending Review')).toBeInTheDocument();
  });
});
