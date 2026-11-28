import { useRef, useState } from 'react';

export default function StudentSubmitRealPage({
  techStacks,
  submissions = [],
  onRefresh,
  onNavigate,
  submitLink,
  submitUpload,
  startEvaluation,
  openAssignmentFile,
}) {
  const [sourceType, setSourceType] = useState('');
  const [techStackId, setTechStackId] = useState('');
  const [title, setTitle] = useState('');
  const [githubLink, setGithubLink] = useState('');
  const [sharepointLink, setSharepointLink] = useState('');
  const [projectFiles, setProjectFiles] = useState([]);
  const [reportFiles, setReportFiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [submitStage, setSubmitStage] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const projectFilesInputRef = useRef(null);
  const projectFolderInputRef = useRef(null);
  const reportFilesInputRef = useRef(null);

  const hasTechStacks = techStacks.length > 0;
  const submittedCategoryIds = new Set(submissions.map((submission) => Number(submission.tech_stack_id)));
  const availableCategoryCount = techStacks.filter((stack) => !submittedCategoryIds.has(Number(stack.id))).length;
  const selectedCategory = techStacks.find((stack) => String(stack.id) === String(techStackId)) ?? null;
  const allowedFileTypes = selectedCategory?.allowed_file_types || '';
  const assignmentFiles = selectedCategory?.assignment_files?.length
    ? selectedCategory.assignment_files
    : (selectedCategory?.assignment_filenames || []).map((filename, index) => ({ index, filename }));
  const selectedCategoryAlreadySubmitted = techStackId
    ? submittedCategoryIds.has(Number(techStackId))
    : false;

  function parseAllowedFileTypes(value) {
    return value
      .replace(/;/g, ',')
      .split(',')
      .map((item) => item.trim().toLowerCase())
      .filter(Boolean)
      .map((item) => (item.startsWith('.') ? item : `.${item}`));
  }

  function fileKey(file) {
    return [
      file.name,
      file.size,
      file.lastModified,
      file.webkitRelativePath || '',
    ].join('::');
  }

  function mergeFiles(currentFiles, incomingFiles) {
    const merged = [...currentFiles];
    const seen = new Set(currentFiles.map(fileKey));

    for (const file of incomingFiles) {
      const key = fileKey(file);
      if (!seen.has(key)) {
        merged.push(file);
        seen.add(key);
      }
    }

    return merged;
  }

  function appendProjectFiles(fileList) {
    const incomingFiles = Array.from(fileList ?? []);
    if (!incomingFiles.length) return;
    const allowedExtensions = parseAllowedFileTypes(allowedFileTypes);
    if (allowedExtensions.length) {
      const invalidFiles = incomingFiles.filter((file) => {
        const extension = file.name.includes('.') ? `.${file.name.split('.').pop().toLowerCase()}` : '';
        return !allowedExtensions.includes(extension);
      });
      if (invalidFiles.length) {
        setError(
          `Invalid file type for this category. Allowed: ${allowedExtensions.join(', ')}. Rejected: ${invalidFiles
            .slice(0, 5)
            .map((file) => file.name)
            .join(', ')}.`,
        );
        return;
      }
    }
    setProjectFiles((current) => mergeFiles(current, incomingFiles));
    setError('');
    if (projectFilesInputRef.current) projectFilesInputRef.current.value = '';
    if (projectFolderInputRef.current) projectFolderInputRef.current.value = '';
  }

  function appendReportFiles(fileList) {
    const incomingFiles = Array.from(fileList ?? []);
    if (!incomingFiles.length) return;
    setReportFiles((current) => mergeFiles(current, incomingFiles));
    if (reportFilesInputRef.current) reportFilesInputRef.current.value = '';
  }

  function removeProjectFile(targetFile) {
    const targetKey = fileKey(targetFile);
    setProjectFiles((current) => {
      const nextFiles = current.filter((file) => fileKey(file) !== targetKey);
      if (nextFiles.length) setError('');
      return nextFiles;
    });
  }

  function removeReportFile(targetFile) {
    const targetKey = fileKey(targetFile);
    setReportFiles((current) => current.filter((file) => fileKey(file) !== targetKey));
  }

  function resetForm() {
    setTechStackId('');
    setSourceType('');
    setTitle('');
    setGithubLink('');
    setSharepointLink('');
    setProjectFiles([]);
    setReportFiles([]);
  }

  async function handleAssignmentOpen(file) {
    if (!selectedCategory || !openAssignmentFile) return;
    setMessage('');
    setError('');
    try {
      await openAssignmentFile(selectedCategory.id, file.index, file.filename);
    } catch (err) {
      setError(err.message || 'Failed to open reference file');
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setMessage('');
    setError('');
    setLoading(true);
    setSubmitStage('saving');

    try {
      if (!techStackId) {
        throw new Error('Select a category.');
      }
      if (selectedCategoryAlreadySubmitted) {
        throw new Error('You already submitted for this category. Delete the existing submission before submitting again.');
      }
      if (!sourceType) {
        throw new Error('Select a source type.');
      }

      let createdSubmission = null;
      if (sourceType === 'file') {
        if (!projectFiles.length) {
          throw new Error('Select at least one project file to upload.');
        }

        createdSubmission = await submitUpload({
          tech_stack_id: techStackId,
          title,
          project_files: projectFiles,
          report_files: reportFiles,
        });
      } else {
        createdSubmission = await submitLink({
          tech_stack_id: Number(techStackId),
          title,
          github_link: sourceType === 'github' ? githubLink : null,
          sharepoint_link: sourceType === 'sharepoint' ? sharepointLink : null,
        });
      }

      try {
        setSubmitStage('evaluating');
        await startEvaluation(createdSubmission.id);
        setMessage('Submission saved and evaluation started. You can track feedback in My submissions.');
      } catch (err) {
        setError(`Submission was saved, but evaluation could not be started: ${err.message || 'Unknown error'}`);
      }

      resetForm();
      await onRefresh();
      onNavigate('/student/submissions');
    } catch (err) {
      setError(err.message || 'Failed to submit project');
    } finally {
      setLoading(false);
      setSubmitStage('');
    }
  }

  return (
    <div>
      <section className="rounded-[24px] bg-white p-6 shadow-soft">
        <div>
          <h2 className="text-3xl font-bold tracking-tight text-ink">
            Choose a category and provide your project source to begin evaluation.
          </h2>
        </div>

        {!hasTechStacks ? (
          <div className="mt-6 rounded-2xl bg-amber-50 px-4 py-4 text-sm text-amber-700">
            No categories are configured yet. An admin needs to create a category before students can submit.
          </div>
        ) : null}

        {hasTechStacks && availableCategoryCount === 0 ? (
          <div className="mt-6 rounded-2xl bg-blue-50 px-4 py-4 text-sm leading-6 text-blue-700">
            You have already submitted once for every available category. To resubmit for a category, delete the existing
            submission from My submissions first.
          </div>
        ) : null}

        <form className="mt-8 space-y-5" onSubmit={handleSubmit}>
          <div className="grid gap-5 md:grid-cols-2">
            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-600">Category</span>
              <select
                value={techStackId}
                onChange={(event) => {
                  const nextTechStackId = event.target.value;
                  const nextCategory = techStacks.find((stack) => String(stack.id) === String(nextTechStackId));
                  setTechStackId(nextTechStackId);
                  setTitle(nextCategory?.name || '');
                  setProjectFiles([]);
                  setError('');
                }}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                disabled={!hasTechStacks}
                required
              >
                <option value="" disabled>
                  Select a category
                </option>
                {techStacks.map((stack) => {
                  const alreadySubmitted = submittedCategoryIds.has(Number(stack.id));
                  return (
                  <option key={stack.id} value={stack.id} disabled={alreadySubmitted}>
                    {alreadySubmitted ? `${stack.name} - already submitted` : stack.name}
                  </option>
                  );
                })}
              </select>
              <div className="mt-2 text-xs leading-5 text-slate-500">
                Each category accepts one submission. Delete the old submission before submitting again for the same category.
              </div>
              {allowedFileTypes ? (
                <div className="mt-2 rounded-xl bg-blue-50 px-4 py-3 text-xs leading-5 text-blue-700">
                  Allowed project files for this category: {parseAllowedFileTypes(allowedFileTypes).join(', ')}
                </div>
              ) : null}
              {assignmentFiles.length ? (
                <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
                  <div className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Reference files</div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {assignmentFiles.map((file) => (
                      <button
                        key={`${file.filename}-${file.index}`}
                        type="button"
                        onClick={() => handleAssignmentOpen(file)}
                        className="max-w-full truncate rounded-lg border border-primary/20 bg-white px-3 py-2 text-left text-xs font-semibold text-primary transition hover:bg-primary/5"
                        title={`Open ${file.filename} in a new tab`}
                      >
                        {file.filename}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </label>

            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-600">Source type</span>
              <select
                value={sourceType}
                onChange={(event) => {
                  setSourceType(event.target.value);
                }}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                required
              >
                <option value="" disabled>
                  Select a source type
                </option>
                <option value="github">GitHub repository</option>
                <option value="sharepoint">SharePoint link</option>
                <option value="file">File upload</option>
              </select>
            </label>
          </div>

          <label className="block">
            <span className="mb-2 block text-sm font-semibold text-slate-600">Title</span>
            <input
              value={title}
              onChange={(event) => {
                setTitle(event.target.value);
              }}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
              placeholder="e.g. Distributed Consensus Engine"
            />
          </label>

          {sourceType === 'github' ? (
            <label className="block">
              <span className="mb-2 block text-sm font-semibold text-slate-600">GitHub link</span>
              <input
                value={githubLink}
                onChange={(event) => {
                  setGithubLink(event.target.value);
                }}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                placeholder="https://github.com/username/repository"
                required
              />
            </label>
          ) : null}

          {sourceType === 'sharepoint' ? (
            <div className="block">
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-slate-600">SharePoint link</span>
                <input
                  value={sharepointLink}
                  onChange={(event) => {
                    setSharepointLink(event.target.value);
                  }}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
                  placeholder="https://your-org.sharepoint.com/..."
                  required
                />
              </label>
            </div>
          ) : null}

          {sourceType === 'file' ? (
            <div className="grid gap-5 md:grid-cols-2">
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-slate-600">Project files</span>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      onClick={() => projectFilesInputRef.current?.click()}
                      className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
                    >
                      Add files
                    </button>
                    <button
                      type="button"
                      onClick={() => projectFolderInputRef.current?.click()}
                      className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
                    >
                      Add folder
                    </button>
                  </div>
                  <input
                    ref={projectFilesInputRef}
                    type="file"
                    multiple
                    accept={allowedFileTypes}
                    onChange={(event) => appendProjectFiles(event.target.files)}
                    className="hidden"
                  />
                  <input
                    ref={projectFolderInputRef}
                    type="file"
                    multiple
                    webkitdirectory=""
                    directory=""
                    accept={allowedFileTypes}
                    onChange={(event) => appendProjectFiles(event.target.files)}
                    className="hidden"
                  />
                  {projectFiles.length ? (
                    <div className="mt-4 flex flex-wrap gap-2">
                      {projectFiles.map((file) => (
                        <div
                          key={fileKey(file)}
                          className="inline-flex max-w-full items-center gap-2 rounded-full bg-white px-3 py-2 text-xs text-slate-700 shadow-sm"
                        >
                          <span className="truncate">
                            {file.webkitRelativePath || file.name}
                          </span>
                          <button
                            type="button"
                            onClick={() => removeProjectFile(file)}
                            className="rounded-full px-1 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                            aria-label={`Remove ${file.name}`}
                          >
                            x
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="mt-3 text-sm text-slate-500">
                      No files selected yet.
                    </div>
                  )}
                </div>
                {projectFiles.length ? (
                  <div className="mt-2 text-xs text-slate-500">
                    {projectFiles.length} item(s) selected
                  </div>
                ) : null}
              </label>
              <label className="block">
                <span className="mb-2 block text-sm font-semibold text-slate-600">Optional report files</span>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <button
                    type="button"
                    onClick={() => reportFilesInputRef.current?.click()}
                    className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
                  >
                    Add report files
                  </button>
                  <input
                    ref={reportFilesInputRef}
                    type="file"
                    multiple
                    onChange={(event) => appendReportFiles(event.target.files)}
                    className="hidden"
                  />
                  {reportFiles.length ? (
                    <div className="mt-4 flex flex-wrap gap-2">
                      {reportFiles.map((file) => (
                        <div
                          key={fileKey(file)}
                          className="inline-flex max-w-full items-center gap-2 rounded-full bg-white px-3 py-2 text-xs text-slate-700 shadow-sm"
                        >
                          <span className="truncate">{file.name}</span>
                          <button
                            type="button"
                            onClick={() => removeReportFile(file)}
                            className="rounded-full px-1 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                            aria-label={`Remove ${file.name}`}
                          >
                            x
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="mt-3 text-sm text-slate-500">
                      No report files selected.
                    </div>
                  )}
                </div>
                {reportFiles.length ? (
                  <div className="mt-2 text-xs text-slate-500">
                    {reportFiles.length} report file(s) selected
                  </div>
                ) : null}
              </label>
            </div>
          ) : null}

          {error ? <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div> : null}
          {message ? <div className="rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{message}</div> : null}
          {submitStage === 'evaluating' ? (
            <div className="flex items-center gap-3 rounded-xl bg-blue-50 px-4 py-3 text-sm font-semibold text-blue-700">
              <span className="h-5 w-5 animate-spin rounded-full border-2 border-blue-200 border-t-blue-700" aria-hidden="true" />
              Evaluation is running. Please wait while your submission is being reviewed.
            </div>
          ) : null}

          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              formNoValidate
              disabled={loading || !hasTechStacks || availableCategoryCount === 0 || selectedCategoryAlreadySubmitted}
              className="inline-flex items-center gap-2 rounded-xl border border-primary/20 px-5 py-3 text-sm font-bold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? (
                <>
                  <span className="h-4 w-4 animate-spin rounded-full border-2 border-primary/20 border-t-primary" aria-hidden="true" />
                  {submitStage === 'evaluating' ? 'Evaluating...' : 'Submitting...'}
                </>
              ) : (
                'Submit'
              )}
            </button>
          </div>
          <div className="text-xs text-slate-500">
            Submitting saves your project and starts evaluation automatically.
          </div>
        </form>
      </section>
    </div>
  );
}
