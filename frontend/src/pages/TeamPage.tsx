import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Users } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import { Badge, Button, Card, Input, Modal, statusTone } from '../components/ui';

interface Member {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  team_name?: string | null;
  status: string;
}

export function TeamPage() {
  const { role } = useAuth();
  const queryClient = useQueryClient();
  const [inviteOpen, setInviteOpen] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [memberRole, setMemberRole] = useState<'support_agent' | 'support_manager' | 'org_owner'>('support_agent');
  const [teamName, setTeamName] = useState('Support');
  const [error, setError] = useState<string | null>(null);

  const { data: members } = useQuery({
    queryKey: ['team-members'],
    queryFn: () => api.get<Member[]>('/users/team'),
  });

  const invite = useMutation({
    mutationFn: () =>
      api.post('/users/team/invite', {
        email,
        full_name: fullName,
        role_name: memberRole,
        team_name: teamName,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['team-members'] });
      setInviteOpen(false);
      setFullName('');
      setEmail('');
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.message : 'Invite failed'),
  });

  const toggleStatus = useMutation({
    mutationFn: (m: Member) =>
      api.patch(`/users/team/${m.id}`, { status: m.status === 'active' ? 'disabled' : 'active' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['team-members'] }),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Team Management</h1>
          <p className="text-xs text-slate-500 mt-0.5">Manage agents, support managers, and team routing groups.</p>
        </div>
        {role === 'org_owner' && (
          <Button size="sm" onClick={() => setInviteOpen(true)}>
            <Plus className="h-4 w-4" /> Invite Member
          </Button>
        )}
      </div>

      <Card className="overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase text-slate-500">
              <th className="py-3 px-4">Member</th>
              <th className="py-3 px-4">Role</th>
              <th className="py-3 px-4">Team</th>
              <th className="py-3 px-4">Status</th>
              {role === 'org_owner' && <th className="py-3 px-4 text-right">Actions</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {members?.map((m) => (
              <tr key={m.id}>
                <td className="py-3 px-4">
                  <p className="font-medium text-slate-900">{m.full_name}</p>
                  <p className="text-xs text-slate-500">{m.email}</p>
                </td>
                <td className="py-3 px-4">
                  <Badge tone="brand">{m.role.replace('_', ' ')}</Badge>
                </td>
                <td className="py-3 px-4 text-xs text-slate-600">{m.team_name || '—'}</td>
                <td className="py-3 px-4">
                  <Badge tone={statusTone(m.status)}>{m.status}</Badge>
                </td>
                {role === 'org_owner' && (
                  <td className="py-3 px-4 text-right">
                    <Button size="sm" variant="secondary" onClick={() => toggleStatus.mutate(m)}>
                      {m.status === 'active' ? 'Disable' : 'Activate'}
                    </Button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      <Modal open={inviteOpen} onClose={() => setInviteOpen(false)} title="Invite Team Member">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            invite.mutate();
          }}
          className="space-y-4"
        >
          <Input label="Full Name" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
          <Input label="Work Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Role</label>
              <select
                value={memberRole}
                onChange={(e) => setMemberRole(e.target.value as typeof memberRole)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white"
              >
                <option value="support_agent">Support Agent</option>
                <option value="support_manager">Support Manager</option>
                <option value="org_owner">Organization Owner</option>
              </select>
            </div>
            <Input label="Team Name" value={teamName} onChange={(e) => setTeamName(e.target.value)} />
          </div>
          {error && <p className="text-xs text-rose-600">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setInviteOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={invite.isPending}>
              <Users className="h-4 w-4" /> Send Invite
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
