import { Link, Outlet } from 'react-router-dom';
import { Sparkles } from 'lucide-react';

export default function AuthLayout() {
  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center px-4 py-12">
      <Link to="/" className="mb-8 flex items-center gap-2.5">
        <div className="w-10 h-10 bg-primary-900 rounded-xl flex items-center justify-center shadow-sm">
          <Sparkles className="w-5 h-5 text-white" />
        </div>
        <span className="text-2xl font-bold text-primary-950 tracking-tight">SocialPilot AI</span>
      </Link>
      <div className="w-full max-w-md">
        <Outlet />
      </div>
      <p className="mt-8 text-xs text-gray-500">
        &copy; {new Date().getFullYear()} SocialPilot AI. All rights reserved.
      </p>
    </div>
  );
}
