import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '@/services/api';
import type { ApiError } from '@/types';
import Card from '@/components/ui/Card';
import Spinner from '@/components/ui/Spinner';
import Button from '@/components/ui/Button';

export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const [status, setStatus] = useState<'loading' | 'success' | 'error'>(token ? 'loading' : 'error');
  const [message, setMessage] = useState(token ? '' : 'Missing verification token.');

  useEffect(() => {
    if (!token) return;
    (async () => {
      try {
        await api.post('/auth/verify-email', { token });
        setStatus('success');
        setMessage('Your email has been verified. You can now sign in.');
      } catch (err) {
        setStatus('error');
        setMessage((err as ApiError).message || 'Verification failed or link expired.');
      }
    })();
  }, [token]);

  return (
    <Card className="text-center">
      {status === 'loading' && (
        <div className="flex flex-col items-center gap-3 py-4">
          <Spinner />
          <p className="text-sm text-gray-600">Verifying your email...</p>
        </div>
      )}
      {status === 'success' && (
        <div className="space-y-4">
          <h2 className="text-xl font-semibold text-gray-900">Email Verified</h2>
          <p className="text-sm text-gray-600">{message}</p>
          <Link to="/login">
            <Button className="w-full">Sign In</Button>
          </Link>
        </div>
      )}
      {status === 'error' && (
        <div className="space-y-4">
          <h2 className="text-xl font-semibold text-error-600">Verification Failed</h2>
          <p className="text-sm text-gray-600">{message}</p>
          <Link to="/login">
            <Button variant="outline" className="w-full">Back to Login</Button>
          </Link>
        </div>
      )}
    </Card>
  );
}
