import { useState } from 'react';

export default function AuthPage({ onLogin }) {
  const initialForm = {
    name: '',
    email: '',
    password: '',
  };
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState(initialForm);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);

  function updateField(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');
    setSuccess('');
    setLoading(true);

    try {
      if (mode === 'login') {
        await onLogin({ email: form.email, password: form.password });
      } else {
        const payload = {
          name: form.name,
          email: form.email,
          password: form.password,
          role: 'student',
        };
        await onLogin(payload, true);
        setSuccess('Registration successful. You can now sign in.');
        setForm(initialForm);
      }
    } catch (err) {
      setError(err.message || 'Something went wrong');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-surface text-ink">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col justify-center gap-12 px-6 py-12 lg:grid lg:grid-cols-[1.2fr_0.8fr] lg:items-center lg:px-10">
        <section className="rounded-[32px] bg-brand-gradient p-12 text-white shadow-soft lg:p-14">
          <div className="inline-flex rounded-full bg-white/15 px-3 py-1 text-xs font-bold uppercase tracking-[0.2em]">
            AutoEval
          </div>
          <h1 className="mt-6 max-w-2xl text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl lg:leading-[1.02]">
            Academic project evaluation, organized in one place.
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-8 text-blue-100 sm:text-lg">
            AutoEval helps manage project submissions, academic assessments, and evaluation results through a single streamlined platform.
          </p>
        </section>

        <section className="rounded-[32px] bg-white p-8 shadow-soft lg:p-10">
          <div className="mb-8 flex gap-2 rounded-2xl bg-slate-100 p-2">
            <button
              type="button"
              onClick={() => setMode('login')}
              className={`flex-1 rounded-xl px-4 py-3 text-sm font-bold ${mode === 'login' ? 'bg-white text-primary shadow-sm' : 'text-slate-500'}`}
            >
              Login
            </button>
            <button
              type="button"
              onClick={() => setMode('register')}
              className={`flex-1 rounded-xl px-4 py-3 text-sm font-bold ${mode === 'register' ? 'bg-white text-primary shadow-sm' : 'text-slate-500'}`}
            >
              Register
            </button>
          </div>

          <h2 className="text-3xl font-bold tracking-tight text-ink lg:text-4xl">
            {mode === 'login' ? 'Sign in to your workspace' : 'Create your AutoEval account'}
          </h2>
          <p className="mt-2 text-sm text-slate-500">
            {mode === 'login'
              ? 'Use your student or admin credentials to continue.'
              : 'Create a student account to submit projects and review evaluation results.'}
          </p>

          <form className="mt-8 space-y-5" onSubmit={handleSubmit}>
            {mode === 'register' ? (
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-slate-600">Full name</span>
                <input
                  value={form.name}
                  onChange={(event) => updateField('name', event.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                  required
                />
              </label>
            ) : null}

            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-600">Email</span>
              <input
                type="email"
                value={form.email}
                onChange={(event) => updateField('email', event.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                required
              />
            </label>

            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-600">Password</span>
              <input
                type="password"
                value={form.password}
                onChange={(event) => updateField('password', event.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                required
              />
            </label>
            {error ? <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div> : null}
            {success ? <div className="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{success}</div> : null}

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-brand-gradient px-5 py-3.5 text-sm font-bold text-white shadow-soft transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Please wait...' : mode === 'login' ? 'Login' : 'Register'}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
