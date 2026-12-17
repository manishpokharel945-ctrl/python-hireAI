import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Spinner from '@/components/ui/Spinner';

export default function GoogleCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { loginWithGoogle } = useAuth();
  const [errorMsg, setErrorMsg] = useState('');
  const startedRef = useRef(false);

  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;

    const oauthError = params.get('error');
    const oauthErrorDesc = params.get('error_description');
    const code = params.get('code');
    const state = params.get('state');

    if (oauthError) {
      setErrorMsg(oauthErrorDesc || `Google sign-in was cancelled (${oauthError}).`);
      return;
    }

    if (!code || !state) {
      setErrorMsg('Missing Google authorization code or state.');
      return;
    }

    (async () => {
      try {
        await loginWithGoogle(code, state);
        toast.success('Signed in with Google!');
        navigate('/dashboard', { replace: true });
      } catch (err) {
        const apiErr = err as ApiError;
        setErrorMsg(apiErr.message || 'Google sign-in failed. Please try again.');
      }
    })();
  }, [params, loginWithGoogle, navigate]);

  if (errorMsg) {
    return (
      <Card>
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Google Sign-In failed</h2>
        <div role="alert" className="p-3 rounded-lg bg-error-50 text-error-700 text-sm mb-5">
          {errorMsg}
        </div>
        <Link to="/login">
          <Button className="w-full">Back to Sign In</Button>
        </Link>
      </Card>
    );
  }

  return (
    <Card>
      <div className="py-8 flex flex-col items-center justify-center text-center gap-4">
        <Spinner size="lg" />
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Signing you in with Google</h2>
          <p className="text-sm text-gray-500 mt-1">
            Verifying your account and loading your workspace...
          </p>
        </div>
      </div>
    </Card>
  );
}
