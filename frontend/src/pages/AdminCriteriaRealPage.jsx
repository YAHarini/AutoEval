import { useEffect, useRef, useState } from 'react';

const AGENT_OPTIONS = [
  { value: 'code_review_agent', label: 'Code Review Agent' },
  { value: 'documentation_agent', label: 'Documentation Agent' },
  { value: 'plagiarism_agent', label: 'Plagiarism Detection Agent' },
  { value: 'ml_evaluation_agent', label: 'ML Evaluation Agent' },
];

export default function AdminCriteriaRealPage({
  techStacks,
  routeTechStackId,
  listCriteria,
  createCriterion,
  updateCriterion,
  deleteCriterion,
  token,
  onNavigate,
}) {
  const [selectedId, setSelectedId] = useState(routeTechStackId || '');
  const [criteria, setCriteria] = useState([]);
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState({
    agent_name: AGENT_OPTIONS[0].value,
    name: '',
    description: '',
    weight: '1',
    max_score: '10',
  });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [editingCriterionId, setEditingCriterionId] = useState(null);
  const formSectionRef = useRef(null);

  useEffect(() => {
    if (!selectedId && techStacks.length) {
      setSelectedId(String(routeTechStackId || techStacks[0].id));
    }
  }, [techStacks, routeTechStackId, selectedId]);

  useEffect(() => {
    async function loadCriteria() {
      if (!selectedId) return;
      setLoading(true);
      setError('');
      try {
        const data = await listCriteria(selectedId, token);
        setCriteria(data);
      } catch (err) {
        setError(err.message || 'Failed to load criteria');
      } finally {
        setLoading(false);
      }
    }
    loadCriteria();
  }, [selectedId, token]);

  async function handleCreate(event) {
    event.preventDefault();
    setMessage('');
    setError('');
    try {
      await createCriterion(selectedId, {
        ...form,
        weight: Number(form.weight),
        max_score: Number(form.max_score),
      }, token);
      const refreshed = await listCriteria(selectedId, token);
      setCriteria(refreshed);
      setForm({
        agent_name: AGENT_OPTIONS[0].value,
        name: '',
        description: '',
        weight: '1',
        max_score: '10',
      });
      setMessage('Criterion created successfully.');
    } catch (err) {
      setError(err.message || 'Failed to create criterion');
    }
  }

  async function handleUpdate(event) {
    event.preventDefault();
    if (!editingCriterionId) return;
    setMessage('');
    setError('');
    try {
      await updateCriterion(editingCriterionId, {
        ...form,
        weight: Number(form.weight),
        max_score: Number(form.max_score),
      }, token);
      const refreshed = await listCriteria(selectedId, token);
      setCriteria(refreshed);
      setEditingCriterionId(null);
      setForm({
        agent_name: AGENT_OPTIONS[0].value,
        name: '',
        description: '',
        weight: '1',
        max_score: '10',
      });
      setMessage('Criterion updated successfully.');
    } catch (err) {
      setError(err.message || 'Failed to update criterion');
    }
  }

  function handleEditStart(criterion) {
    setEditingCriterionId(criterion.id);
    setForm({
      agent_name: criterion.agent_name,
      name: criterion.name,
      description: criterion.description,
      weight: String(criterion.weight),
      max_score: String(criterion.max_score),
    });
    setMessage('');
    setError('');
    formSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function handleEditCancel() {
    setEditingCriterionId(null);
    setForm({
      agent_name: AGENT_OPTIONS[0].value,
      name: '',
      description: '',
      weight: '1',
      max_score: '10',
    });
  }

  function handleCategoryChange(event) {
    const nextId = event.target.value;
    setSelectedId(nextId);
    setEditingCriterionId(null);
    setMessage('');
    setError('');
    onNavigate(`/admin/criteria/${nextId}`);
  }

  async function handleDelete(criterionId) {
    setMessage('');
    setError('');
    try {
      await deleteCriterion(criterionId, token);
      const refreshed = await listCriteria(selectedId, token);
      setCriteria(refreshed);
      if (editingCriterionId === criterionId) {
        handleEditCancel();
      }
      setMessage('Criterion deleted successfully.');
    } catch (err) {
      setError(err.message || 'Failed to delete criterion');
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[0.85fr_1.15fr]">
      <section className="rounded-[24px] bg-white p-6 shadow-soft">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-3xl font-bold tracking-tight text-ink">Criteria and Rubric</h2>
            <p className="mt-2 text-sm text-slate-500">
              Define clear evaluation criteria for each category so every submission is reviewed against the right standards.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('/admin/categories')}
            className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
          >
            Back
          </button>
        </div>

        <label className="mt-6 block">
          <span className="mb-2 block text-sm font-semibold text-slate-600">Category</span>
          <select
            value={selectedId}
            onChange={handleCategoryChange}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
          >
            {techStacks.map((stack) => (
              <option key={stack.id} value={stack.id}>
                {stack.name}
              </option>
            ))}
          </select>
        </label>

        {loading ? <div className="mt-6 text-sm text-slate-500">Loading criteria...</div> : null}
        {error ? <div className="mt-6 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div> : null}
        {message ? <div className="mt-6 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div> : null}

        <div className="mt-6 space-y-3">
          {criteria.length ? (
            criteria.map((criterion) => (
              <div
                key={criterion.id}
                className={`rounded-2xl border p-4 transition ${
                  editingCriterionId === criterion.id
                    ? 'border-primary bg-primary/5 shadow-soft'
                    : 'border-slate-200'
                }`}
              >
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="text-lg font-bold text-ink">{criterion.name}</div>
                    <div className="mt-1 text-xs font-bold uppercase tracking-[0.14em] text-primary">{criterion.agent_name}</div>
                    <div className="mt-3 text-sm leading-7 text-slate-600">{criterion.description}</div>
                    <div className="mt-3 text-xs text-slate-500">Weight: {criterion.weight} | Max score: {criterion.max_score}</div>
                  </div>
                  <div className="flex shrink-0 flex-col gap-2">
                    <button
                      type="button"
                      onClick={() => handleEditStart(criterion)}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-bold uppercase tracking-[0.12em] text-slate-700 transition hover:bg-slate-100"
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(criterion.id)}
                      className="rounded-xl border border-rose-200 px-3 py-2 text-xs font-bold uppercase tracking-[0.12em] text-rose-700 transition hover:bg-rose-50"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              </div>
            ))
          ) : (
            <div className="rounded-xl bg-amber-50 px-4 py-4 text-sm text-amber-800">
              No criteria are configured for this category yet. Submissions in this category cannot be evaluated until you add a category-specific rubric.
            </div>
          )}
        </div>
      </section>

      <section ref={formSectionRef} className="rounded-[24px] bg-white p-6 shadow-soft">
        <h2 className="text-3xl font-bold tracking-tight text-ink">{editingCriterionId ? 'Edit criterion' : 'Add criterion'}</h2>
        <p className="mt-2 text-sm text-slate-500">
          Add structured criteria to keep scoring consistent across categories and evaluation flows.
        </p>
        {editingCriterionId ? (
          <div className="mt-4 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">
            Editing criterion #{editingCriterionId}. Save changes to update it, or cancel to add a new one.
          </div>
        ) : null}

        <form className="mt-8 grid gap-5 md:grid-cols-2" onSubmit={editingCriterionId ? handleUpdate : handleCreate}>
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Agent name</span>
            <select
              value={form.agent_name}
              onChange={(event) => setForm((current) => ({ ...current, agent_name: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
            >
              {AGENT_OPTIONS.map((agent) => (
                <option key={agent.value} value={agent.value}>
                  {agent.label}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Criterion name</span>
            <input
              value={form.name}
              onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
          </label>

          <label className="block md:col-span-2">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Description</span>
            <textarea
              rows="4"
              value={form.description}
              onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Weight</span>
            <input
              type="number"
              step="0.1"
              value={form.weight}
              onChange={(event) => setForm((current) => ({ ...current, weight: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Max score</span>
            <input
              type="number"
              value={form.max_score}
              onChange={(event) => setForm((current) => ({ ...current, max_score: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
          </label>

          <div className="md:col-span-2">
            <div className="flex gap-3">
              <button
                type="submit"
                disabled={!selectedId}
                className="rounded-xl bg-brand-gradient px-5 py-3 text-sm font-bold text-white shadow-soft transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {editingCriterionId ? 'Save changes' : 'Add criterion'}
              </button>
              {editingCriterionId ? (
                <button
                  type="button"
                  onClick={handleEditCancel}
                  className="rounded-xl border border-slate-300 px-5 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
                >
                  Cancel
                </button>
              ) : null}
            </div>
          </div>
        </form>
      </section>
    </div>
  );
}
