import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Input from '@/components/ui/Input';

export default function AcceptInvitePage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const { isAuthenticated, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleAccept = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const payload = isAuthenticated ? {} : { full_name: fullName, password };
      await api.post(`/team/invitations/${token}/accept`, payload);
      toast.success('Invitation accepted!');
      if (isAuthenticated) {
        await refreshUser();
        navigate('/dashboard');
      } else {
        navigate('/login');
      }
    } catch (err) {
      setError((err as ApiError).message || 'Failed to accept invitation');
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <Card>
        <p className="text-sm text-error-600">Invalid invitation link (missing token).</p>
      </Card>
    );
  }

  return (
    <Card>
      <h2 className="text-xl font-semibold text-gray-900 mb-2">Accept Team Invitation</h2>
      <p className="text-sm text-gray-500 mb-6">
        {isAuthenticated
          ? 'Click below to join this business workspace.'
          : 'Complete your account setup to join the workspace.'}
      </p>
      <form onSubmit={handleAccept} className="space-y-4">
        {error && <div className="p-3 rounded-lg bg-error-50 text-error-700 text-sm">{error}</div>}
        {!isAuthenticated && (
          <>
            <Input
              label="Full Name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
              placeholder="Your full name"
            />
            <Input
              label="Password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              placeholder="At least 8 characters with a number"
            />
          </>
        )}
        <Button type="submit" loading={loading} className="w-full">
          Accept Invitation
        </Button>
      </form>
    </Card>
  );
}
