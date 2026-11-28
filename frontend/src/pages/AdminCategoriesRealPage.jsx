import { useRef, useState } from 'react';

export default function AdminCategoriesRealPage({
  techStacks,
  createTechStack,
  updateTechStack,
  deleteTechStack,
  uploadAssignmentFiles,
  deleteAssignmentFile,
  onRefresh,
  onNavigate,
}) {
  const [form, setForm] = useState({ name: '', description: '', allowed_file_types: '' });
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [uploadingAssignmentId, setUploadingAssignmentId] = useState(null);
  const [deletingAssignmentKey, setDeletingAssignmentKey] = useState('');
  const [pendingAssignmentFiles, setPendingAssignmentFiles] = useState([]);
  const assignmentFileInputRef = useRef(null);

  const selectedCategory = techStacks.find((stack) => String(stack.id) === selectedId) ?? null;
  const editingCategory = editingId && selectedCategory?.id === editingId ? selectedCategory : null;

  function resetForm() {
    setEditingId(null);
    setForm({ name: '', description: '', allowed_file_types: '' });
    setPendingAssignmentFiles([]);
    setMessage('');
    setError('');
    if (assignmentFileInputRef.current) assignmentFileInputRef.current.value = '';
  }

  function startEdit(stack) {
    setSelectedId(String(stack.id));
    setEditingId(stack.id);
    setPendingAssignmentFiles([]);
    setForm({
      name: stack.name,
      description: stack.description || '',
      allowed_file_types: stack.allowed_file_types || '',
    });
    setMessage('');
    setError('');
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setMessage('');
    setError('');
    setLoading(true);
    try {
      if (editingId) {
        const updated = await updateTechStack(editingId, form);
        setSelectedId(String(updated.id));
        setEditingId(null);
        setForm({ name: '', description: '', allowed_file_types: '' });
        setMessage('Category updated successfully.');
        await onRefresh();
      } else {
        const created = await createTechStack(form);
        if (created?.tech_stack_id) {
          if (pendingAssignmentFiles.length) {
            await uploadAssignmentFiles(created.tech_stack_id, pendingAssignmentFiles);
          }
          setSelectedId(String(created.tech_stack_id));
        }
        setForm({ name: '', description: '', allowed_file_types: '' });
        setPendingAssignmentFiles([]);
        if (assignmentFileInputRef.current) assignmentFileInputRef.current.value = '';
        setMessage(
          pendingAssignmentFiles.length
            ? 'Category created and reference files uploaded successfully.'
            : 'Category created successfully.',
        );
        await onRefresh();
      }
    } catch (err) {
      setError(err.message || `Failed to ${editingId ? 'update' : 'create'} category`);
    } finally {
      setLoading(false);
    }
  }

  async function confirmDelete(category = selectedCategory) {
    if (!category) return;

    setMessage('');
    setError('');
    setLoading(true);
    try {
      await deleteTechStack(category.id);
      await onRefresh();
      setSelectedId('');
      resetForm();
      setPendingDelete(null);
      setMessage('Category deleted successfully.');
    } catch (err) {
      setError(err.message || 'Failed to delete category');
    } finally {
      setLoading(false);
    }
  }

  async function handleAssignmentUpload(event) {
    const files = Array.from(event.target.files ?? []);
    if (!files.length) return;

    if (!editingCategory) {
      setPendingAssignmentFiles((current) => [...current, ...files]);
      if (assignmentFileInputRef.current) assignmentFileInputRef.current.value = '';
      return;
    }

    setMessage('');
    setError('');
    setUploadingAssignmentId(editingCategory.id);
    try {
      await uploadAssignmentFiles(editingCategory.id, files);
      await onRefresh();
      setMessage('Assignment file uploaded successfully.');
    } catch (err) {
      setError(err.message || 'Failed to upload assignment file');
    } finally {
      setUploadingAssignmentId(null);
      if (assignmentFileInputRef.current) assignmentFileInputRef.current.value = '';
    }
  }

  function removePendingAssignmentFile(targetIndex) {
    setPendingAssignmentFiles((current) => current.filter((_, index) => index !== targetIndex));
  }

  async function handleAssignmentDelete(category, fileIndex) {
    setMessage('');
    setError('');
    setDeletingAssignmentKey(`${category.id}-${fileIndex}`);
    try {
      await deleteAssignmentFile(category.id, fileIndex);
      await onRefresh();
      setMessage('Assignment file removed successfully.');
    } catch (err) {
      setError(err.message || 'Failed to remove assignment file');
    } finally {
      setDeletingAssignmentKey('');
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[0.9fr_1.1fr]">
      <section className="rounded-[24px] bg-white p-6 shadow-soft">
        <div className="space-y-3">
          {techStacks.length ? (
            techStacks.map((stack) => (
              <div
                key={stack.id}
                className={`w-full rounded-2xl border px-4 py-4 text-left transition ${
                  String(stack.id) === selectedId
                    ? 'border-primary bg-primary/5'
                    : 'border-slate-200 bg-slate-50 hover:border-primary/30'
                }`}
              >
                <button
                  type="button"
                  onClick={() => setSelectedId(String(stack.id))}
                  className="block w-full text-left"
                >
                  <div className="font-semibold text-ink">{stack.name}</div>
                  <div className="mt-1 break-words text-sm leading-6 text-slate-500">{stack.description}</div>
                  <div className="mt-2 break-all text-xs font-semibold leading-5 text-slate-500">
                    Allowed files: {stack.allowed_file_types || 'Not configured'}
                  </div>
                  <div className="mt-2 break-all text-xs font-semibold leading-5 text-slate-500">
                    Assignment files: {stack.assignment_filenames?.length ? stack.assignment_filenames.join(', ') : 'None'}
                  </div>
                </button>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => startEdit(stack)}
                    className="rounded-xl border border-slate-300 px-3 py-2 text-xs font-bold uppercase tracking-[0.12em] text-slate-700 transition hover:bg-white"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingDelete(stack)}
                    className="rounded-xl border border-rose-200 px-3 py-2 text-xs font-bold uppercase tracking-[0.12em] text-rose-700 transition hover:bg-rose-50"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))
          ) : (
            <div className="rounded-xl bg-slate-50 px-4 py-4 text-sm text-slate-500">No categories configured yet.</div>
          )}
        </div>

        <button
          type="button"
          onClick={() => selectedId && onNavigate(`/admin/criteria/${selectedId}`)}
          disabled={!selectedId}
          className="mt-6 rounded-xl border border-primary/20 px-4 py-3 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Open criteria and rubric
        </button>
      </section>

      <section className="rounded-[24px] bg-white p-6 shadow-soft">
        <h2 className="text-3xl font-bold tracking-tight text-ink">{editingId ? 'Edit category' : 'Create a new category'}</h2>
        <p className="mt-2 text-sm text-slate-500">
          {editingId
            ? 'Update the selected category name and description.'
            : 'Add a category to support a new project type and connect it to its own evaluation workflow. After creating it, add criteria and rubric before using it for evaluation.'}
        </p>

        <form className="mt-8 space-y-5" onSubmit={handleSubmit}>
          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Category name</span>
            <input
              value={form.name}
              onChange={(event) => setForm((current) => ({ ...current, name: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Description</span>
            <textarea
              rows="5"
              value={form.description}
              onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
          </label>

          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Allowed project file types</span>
            <input
              value={form.allowed_file_types}
              onChange={(event) => setForm((current) => ({ ...current, allowed_file_types: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              required
            />
            <div className="mt-2 text-xs leading-5 text-slate-500">
              Enter the file extensions students may upload for this category, separated by commas. Example: .py, .md, .pdf
            </div>
          </label>

          {editingCategory ? (
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <div>
                <h3 className="text-base font-bold text-ink">
                  Reference files for {editingCategory.name} <span className="font-semibold text-slate-500">(optional)</span>
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  Upload questions, tasks, project statements, or synopsis files.
                </p>
              </div>
              {editingCategory.assignment_filenames?.length ? (
                <div className="space-y-2">
                  {editingCategory.assignment_filenames.map((filename, index) => (
                    <div key={`${filename}-${index}`} className="flex items-center justify-between gap-3 rounded-xl bg-white px-3 py-2 text-sm text-slate-700">
                      <span className="truncate">{filename}</span>
                      <button
                        type="button"
                        onClick={() => handleAssignmentDelete(editingCategory, index)}
                        disabled={deletingAssignmentKey === `${editingCategory.id}-${index}`}
                        className="rounded-lg border border-rose-200 px-3 py-1 text-xs font-bold uppercase tracking-[0.12em] text-rose-700 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {deletingAssignmentKey === `${editingCategory.id}-${index}` ? 'Removing...' : 'Remove'}
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="rounded-xl bg-white px-3 py-3 text-sm text-slate-500">
                  No reference files uploaded.
                </div>
              )}
              <button
                type="button"
                onClick={() => assignmentFileInputRef.current?.click()}
                disabled={uploadingAssignmentId === editingCategory.id}
                className="rounded-xl border border-primary/20 px-4 py-3 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {uploadingAssignmentId === editingCategory.id ? 'Uploading...' : 'Upload reference files'}
              </button>
              <input
                ref={assignmentFileInputRef}
                type="file"
                multiple
                onChange={handleAssignmentUpload}
                className="hidden"
              />
            </div>
          ) : (
            <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <div>
                <h3 className="text-base font-bold text-ink">Reference files for new category <span className="font-semibold text-slate-500">(optional)</span></h3>
                <p className="mt-1 text-sm text-slate-500">
                  Add questions, tasks, project statements, or synopsis files while creating this category.
                </p>
              </div>
              {pendingAssignmentFiles.length ? (
                <div className="space-y-2">
                  {pendingAssignmentFiles.map((file, index) => (
                    <div key={`${file.name}-${file.size}-${file.lastModified}-${index}`} className="flex items-center justify-between gap-3 rounded-xl bg-white px-3 py-2 text-sm text-slate-700">
                      <span className="truncate">{file.name}</span>
                      <button
                        type="button"
                        onClick={() => removePendingAssignmentFile(index)}
                        className="rounded-lg border border-rose-200 px-3 py-1 text-xs font-bold uppercase tracking-[0.12em] text-rose-700 transition hover:bg-rose-50"
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="rounded-xl bg-white px-3 py-3 text-sm text-slate-500">
                  No reference files selected.
                </div>
              )}
              <button
                type="button"
                onClick={() => assignmentFileInputRef.current?.click()}
                className="rounded-xl border border-primary/20 px-4 py-3 text-sm font-semibold text-primary transition hover:bg-primary/5"
              >
                Choose reference files
              </button>
              <input
                ref={assignmentFileInputRef}
                type="file"
                multiple
                onChange={handleAssignmentUpload}
                className="hidden"
              />
            </div>
          )}

          {error ? <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div> : null}
          {message ? <div className="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div> : null}

          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-brand-gradient px-5 py-3 text-sm font-bold text-white shadow-soft transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Saving...' : editingId ? 'Save changes' : 'Create category'}
          </button>
          {editingId ? (
            <button
              type="button"
              onClick={resetForm}
              className="ml-3 rounded-xl border border-slate-300 px-5 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
            >
              Cancel
            </button>
          ) : null}
        </form>
      </section>

      {pendingDelete ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/60 px-4 py-6">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-soft">
            <h2 className="text-2xl font-bold tracking-tight text-ink">Delete category</h2>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              Delete "{pendingDelete.name}" and its criteria and rubric?
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setPendingDelete(null)}
                disabled={loading}
                className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => confirmDelete(pendingDelete)}
                disabled={loading}
                className="rounded-xl bg-rose-700 px-4 py-2 text-sm font-bold text-white transition hover:bg-rose-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
