import React, { useState } from 'react';
import { Eye, EyeOff, Lock, Mail, User as UserIcon, Loader2, AlertCircle } from 'lucide-react';
import { api, ApiError } from '../api/client';
import { UserResponse } from '../types/api';

interface AuthPageProps {
  onAuthSuccess: (user: UserResponse) => void;
}

export const AuthPage: React.FC<AuthPageProps> = ({ onAuthSuccess }) => {
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsLoading(true);

    try {
      if (isRegister) {
        await api.auth.register({
          email: email.trim(),
          display_name: displayName.trim(),
          password,
        });
        // Auto-login after registration
        await api.auth.login({
          email: email.trim(),
          password,
        });
      } else {
        await api.auth.login({
          email: email.trim(),
          password,
        });
      }

      const me = await api.auth.getMe();
      onAuthSuccess(me);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.detail);
      } else {
        setError('Authentication failed. Please check your credentials.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col justify-center items-center px-4 py-12">
      <div className="w-full max-w-md space-y-8">
        <header className="text-center space-y-2">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-pine-light text-pine mb-2">
            <Lock className="w-6 h-6" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slateInk-primary">
            Smart Expense Splitter
          </h1>
          <p className="text-sm text-slateInk-secondary">
            {isRegister
              ? 'Create your account to start managing shared expenses'
              : 'Sign in to access your groups and financial ledgers'}
          </p>
        </header>

        <div className="bg-surface border border-hairline rounded-2xl p-6 sm:p-8 shadow-sm">
          {error && (
            <div
              role="alert"
              className="mb-6 flex items-center gap-2.5 p-3.5 bg-crimsonDebt-light border border-crimsonDebt/30 rounded-xl text-crimsonDebt text-xs font-medium"
            >
              <AlertCircle className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {isRegister && (
              <div className="space-y-1.5">
                <label
                  htmlFor="auth-name"
                  className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
                >
                  Full Name / Display Name
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slateInk-secondary">
                    <UserIcon className="w-4 h-4" aria-hidden="true" />
                  </div>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    autoComplete="name"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="e.g. Can Yilmaz"
                    className="w-full pl-9 pr-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                  />
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <label
                htmlFor="auth-email"
                className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
              >
                Email Address
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slateInk-secondary">
                  <Mail className="w-4 h-4" aria-hidden="true" />
                </div>
                <input
                  id="auth-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full pl-9 pr-3 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="auth-password"
                className="block text-xs font-semibold uppercase tracking-wider text-slateInk-secondary"
              >
                Password
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slateInk-secondary">
                  <Lock className="w-4 h-4" aria-hidden="true" />
                </div>
                <input
                  id="auth-password"
                  type={showPassword ? 'text' : 'password'}
                  required
                  minLength={8}
                  autoComplete={isRegister ? 'new-password' : 'current-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full pl-9 pr-10 py-2 bg-canvas/60 border border-hairline rounded-lg text-sm text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-pressed={showPassword}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute inset-y-0 right-0 pr-3 flex items-center text-slateInk-secondary hover:text-slateInk-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine rounded"
                >
                  {showPassword ? (
                    <EyeOff className="w-4 h-4" aria-hidden="true" />
                  ) : (
                    <Eye className="w-4 h-4" aria-hidden="true" />
                  )}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isLoading}
              className="w-full mt-2 inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-pine hover:bg-pine-hover disabled:opacity-50 text-white text-sm font-semibold shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine"
            >
              {isLoading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  <span>Processing...</span>
                </>
              ) : isRegister ? (
                'Create Account'
              ) : (
                'Sign In'
              )}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-hairline text-center">
            <button
              type="button"
              onClick={() => {
                setIsRegister(!isRegister);
                setError(null);
              }}
              className="text-xs font-semibold text-pine hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-pine rounded px-1"
            >
              {isRegister
                ? 'Already have an account? Sign in here'
                : "Don't have an account yet? Register here"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
