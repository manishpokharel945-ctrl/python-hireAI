import { useState } from 'react';
import toast from 'react-hot-toast';
import { api } from '@/services/api';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';

interface GoogleAuthButtonProps {
  label?: string;
  onError?: (message: string) => void;
}

export default function GoogleAuthButton({
  label = 'Continue with Google',
  onError,
}: GoogleAuthButtonProps) {
  const [loading, setLoading] = useState(false);

  const handleClick = async () => {
    setLoading(true);
    onError?.('');
    try {
      const { url } = await api.get<{ url: string; state: string }>('/auth/google/url');
      window.location.assign(url);
    } catch (err) {
      const apiErr = err as ApiError;
      const message =
        apiErr.message || 'Unable to start Google Sign-In. Please try again.';
      onError?.(message);
      toast.error(message);
      setLoading(false);
    }
  };

  return (
    <Button
      type="button"
      variant="secondary"
      loading={loading}
      onClick={handleClick}
      className="w-full flex items-center justify-center gap-3 bg-white hover:bg-gray-50 text-gray-800 border border-gray-300 shadow-xs font-medium"
    >
      <svg className="w-5 h-5 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
        <path
          fill="#4285F4"
          d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
        />
        <path
          fill="#34A853"
          d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
        />
        <path
          fill="#FBBC05"
          d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
        />
        <path
          fill="#EA4335"
          d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
        />
      </svg>
      <span>{label}</span>
    </Button>
  );
}
