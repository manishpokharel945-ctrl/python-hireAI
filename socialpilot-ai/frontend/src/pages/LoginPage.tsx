import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import GoogleAuthButton from '@/features/auth/GoogleAuthButton';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Input from '@/components/ui/Input';

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const [serverError, setServerError] = useState('');
  const { login } = useAuth();
  const navigate = useNavigate();

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginForm) => {
    setServerError('');
    try {
      await login(values.email, values.password);
      toast.success('Welcome back!');
      navigate('/dashboard');
    } catch (err) {
      const apiErr = err as ApiError;
      setServerError(apiErr.message || 'Invalid email or password');
    }
  };

  return (
    <Card>
      <h2 className="text-xl font-semibold text-gray-900 mb-1">Sign in to your account</h2>
      <p className="text-sm text-gray-500 mb-6">Enter your credentials to access your workspace.</p>

      <GoogleAuthButton onError={setServerError} />

      <div className="relative my-5">
        <div className="absolute inset-0 flex items-center" aria-hidden="true">
          <div className="w-full border-t border-gray-200" />
        </div>
        <div className="relative flex justify-center text-xs uppercase">
          <span className="bg-white px-2.5 text-gray-500 font-medium">or continue with email</span>
        </div>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        {serverError && (
          <div role="alert" className="p-3 rounded-lg bg-error-50 text-error-700 text-sm">
            {serverError}
          </div>
        )}
        <Input
          label="Email"
          type="email"
          autoComplete="email"
          placeholder="you@business.com"
          error={errors.email?.message}
          {...register('email')}
        />
        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          placeholder="••••••••"
          error={errors.password?.message}
          {...register('password')}
        />
        <Button type="submit" loading={isSubmitting} className="w-full">
          Sign In
        </Button>
      </form>
      <div className="mt-5 text-center text-sm text-gray-500 space-y-2">
        <p>
          <Link to="/forgot-password" className="text-accent-600 hover:text-accent-700 font-medium">
            Forgot password?
          </Link>
        </p>
        <p>
          Don&apos;t have an account?{' '}
          <Link to="/register" className="text-accent-600 hover:text-accent-700 font-medium">
            Sign up
          </Link>
        </p>
      </div>
    </Card>
  );
}
