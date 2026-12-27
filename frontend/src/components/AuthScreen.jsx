import { useState } from 'react';
import { ArrowUpRight, Eye, EyeOff, Loader2, Lock, Mail, ShieldCheck, User } from 'lucide-react';
import { authApi, setAuthToken } from '../services/api.js';
import reactorArtwork from '../assets/jarvis-reactor.webp';

export default function AuthScreen({ appSettings, onAuthenticated, onNotify }) {
  const allowRegistration = appSettings?.allow_registration !== false;
  const [mode, setMode] = useState('login');
  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setError('Please enter a valid email address.');
      return;
    }
    if (mode === 'register') {
      if (!displayName.trim()) {
        setError('Please enter your name.');
        return;
      }
      if (password.length < 8 || !/[a-zA-Z]/.test(password) || !/\d/.test(password)) {
        setError('Password must be at least 8 characters and include a letter and a number.');
        return;
      }
    } else if (!password) {
      setError('Please enter your password.');
      return;
    }

    setSubmitting(true);
    try {
      const result = mode === 'register'
        ? await authApi.register({
            email: trimmedEmail,
            display_name: displayName.trim(),
            password,
          })
        : await authApi.login({
            email: trimmedEmail,
            password,
          });
      setAuthToken(result.access_token);
      onNotify?.(
        mode === 'register'
          ? `Account created. Welcome, ${result.user.display_name}.`
          : `Welcome back, ${result.user.display_name}.`,
        'success'
      );
      onAuthenticated(result.user);
    } catch (err) {
      setError(err.message || 'Authentication failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="studio-auth">
      <section className="studio-auth-cover" aria-labelledby="auth-title">
        <img src={reactorArtwork} alt="" />
        <div className="hud-frame" aria-hidden="true" />
        <div className="studio-brand">
          <span className="studio-mark" aria-hidden="true" />
          <span>J.A.R.V.I.S.</span>
        </div>
        <div className="studio-auth-copy">
          <h1 id="auth-title">Your command<br /><em>center.</em></h1>
          <p>Talk to JARVIS, find answers, and put your next idea to work.</p>
        </div>
      </section>
      <section className="studio-auth-panel" aria-labelledby="auth-form-title">
        <div className="studio-auth-form">
          <h2 id="auth-form-title">{mode === 'register' ? 'Create your account' : 'Welcome back'}</h2>
          <p className="studio-auth-intro">{mode === 'register' ? 'Set up your private Jarvis workspace.' : 'Sign in to your Jarvis workspace.'}</p>

          {allowRegistration && (
            <div className="grid grid-cols-2 gap-1.5 p-1 rounded-xl bg-gray-950 border border-gray-800/80 mb-6">
              {[
                { id: 'login', label: 'Sign In' },
                { id: 'register', label: 'Create Account' },
              ].map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setMode(item.id);
                    setError('');
                  }}
                  aria-pressed={mode === item.id}
                  className={`py-2 rounded-lg text-sm font-medium transition-all ${
                    mode === item.id
                      ? 'bg-cyan-950/50 text-cyan-300 border border-cyan-800/60'
                      : 'text-gray-500 hover:text-gray-300 border border-transparent'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {mode === 'register' && (
              <div>
                <label htmlFor="auth-name" className="block text-[10px] font-mono uppercase tracking-widest text-gray-400 mb-1.5">
                  Name
                </label>
                <div className="relative flex items-center">
                  <User size={14} className="absolute left-3.5 text-gray-500 pointer-events-none" />
                  <input
                    id="auth-name"
                    type="text"
                    autoComplete="name"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="How should JARVIS address you?"
                    className="w-full rounded-xl bg-gray-950 border border-gray-800 focus:border-cyan-500/60 pl-10 pr-3.5 py-2.5 text-xs font-mono text-gray-100 placeholder-gray-600 outline-none transition-colors"
                  />
                </div>
              </div>
            )}

            <div>
              <label htmlFor="auth-email" className="block text-[10px] font-mono uppercase tracking-widest text-gray-400 mb-1.5">
                Email Address
              </label>
              <div className="relative flex items-center">
                <Mail size={14} className="absolute left-3.5 text-gray-500 pointer-events-none" />
                <input
                  id="auth-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl bg-gray-950 border border-gray-800 focus:border-cyan-500/60 pl-10 pr-3.5 py-2.5 text-xs font-mono text-gray-100 placeholder-gray-600 outline-none transition-colors"
                />
              </div>
            </div>

            <div>
              <label htmlFor="auth-password" className="block text-[10px] font-mono uppercase tracking-widest text-gray-400 mb-1.5">
                Password
              </label>
              <div className="relative flex items-center">
                <Lock size={14} className="absolute left-3.5 text-gray-500 pointer-events-none" />
                <input
                  id="auth-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'register' ? 'Min 8 chars, letters & numbers' : 'Enter your password'}
                  className="w-full rounded-xl bg-gray-950 border border-gray-800 focus:border-cyan-500/60 pl-10 pr-10 py-2.5 text-xs font-mono text-gray-100 placeholder-gray-600 outline-none transition-colors"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(prev => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3 text-gray-500 hover:text-gray-300 transition-colors"
                >
                  {showPassword ? <EyeOff size={14} /> : <Eye size={14} />}
                </button>
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-red-500/40 bg-red-950/30 px-3.5 py-2.5 text-xs font-mono text-red-200 leading-relaxed" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="studio-auth-submit"
            >
              {submitting && <Loader2 size={14} className="animate-spin" />}
              {mode === 'register' ? 'Create Account' : 'Sign In'}
              {!submitting && <ArrowUpRight size={17} />}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-gray-800/70 flex items-center justify-between text-[10px] font-mono text-gray-500">
            <span className="flex items-center gap-1.5">
              <ShieldCheck size={12} className="text-cyan-500" />
              Isolated per-user storage
            </span>
            <span className={appSettings?.ai_configured === false ? 'text-amber-400' : 'text-emerald-400'}>
              {!appSettings ? 'Server unavailable' : appSettings.ai_configured ? 'AI ready' : 'AI key needed'}
            </span>
          </div>
        </div>
      </section>
    </main>
  );
}
