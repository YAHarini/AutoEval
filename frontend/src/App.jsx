import { useEffect, useMemo, useState } from 'react';
import AppShell from './components/AppShell';
import AuthPage from './pages/AuthPage';
import StudentDashboardRealPage from './pages/StudentDashboardRealPage';
import StudentSubmitRealPage from './pages/StudentSubmitRealPage';
import StudentSubmissionsRealPage from './pages/StudentSubmissionsRealPage';
import SubmissionDetailRealPage from './pages/SubmissionDetailRealPage';
import ProfileSettingsPage from './pages/ProfileSettingsPage';
import AdminDashboardRealPage from './pages/AdminDashboardRealPage';
import AdminCategoriesRealPage from './pages/AdminCategoriesRealPage';
import AdminCriteriaRealPage from './pages/AdminCriteriaRealPage';
import AdminReportsRealPage from './pages/AdminReportsRealPage';
import { apiRequest, ApiError, downloadFile, openFileInNewTab } from './lib/api';

const STORAGE_KEY = 'autoeval-auth';

function saveStoredAuth(value) {
  if (!value) {
    window.localStorage.removeItem(STORAGE_KEY);
    return;
  }
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
}

function parseHash() {
  const raw = window.location.hash.replace(/^#/, '');
  return raw || '/';
}

function useRoute() {
  const [route, setRoute] = useState(parseHash());

  useEffect(() => {
    function handleHashChange() {
      setRoute(parseHash());
    }
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  function navigate(path) {
    window.location.hash = path;
  }

  return [route, navigate];
}

function routeMeta(route, role) {
  if (route.startsWith('/student/submit')) return { title: 'Project submission', subtitle: 'Submit via GitHub, SharePoint, or file upload.' };
  if (route.startsWith('/student/submissions/')) return { title: 'Submission detail', subtitle: 'Review the submission record, score, and feedback report.' };
  if (route.startsWith('/student/submissions')) return { title: 'My submissions', subtitle: 'Track evaluation progress and open detailed reports.' };
  if (route.startsWith('/student/profile')) return { title: 'Profile settings', subtitle: 'Keep your profile up to date so your account information stays accurate and accessible.' };
  if (route.startsWith('/admin/categories')) return { title: 'Category management', subtitle: 'Organize project categories and keep evaluation flows aligned with each submission type.' };
  if (route.startsWith('/admin/criteria')) return { title: 'Criteria and Rubric management', subtitle: 'Define the scoring criteria and rubric used in project evaluation.' };
  if (route.startsWith('/admin/reports')) return { title: 'Report history', subtitle: 'Browse completed evaluation reports and score history across submissions.' };
  if (route.startsWith('/admin/submissions/')) return { title: 'Submission report', subtitle: 'Inspect one submission and its detailed evaluation outcome.' };
  if (route.startsWith('/admin/profile')) return { title: 'Profile settings', subtitle: 'Keep your profile up to date so your account information stays accurate and accessible.' };
  if (role === 'admin') return { title: 'Admin dashboard', subtitle: 'Monitor submissions, evaluation status, scores, and generated reports.' };
  return { title: 'Student dashboard', subtitle: 'Submit projects and track real evaluation progress.' };
}

async function loginRequest(payload) {
  return apiRequest('/login', { method: 'POST', body: payload });
}

async function registerRequest(payload) {
  return apiRequest('/register', { method: 'POST', body: payload });
}

function buildNav(role) {
  if (role === 'admin') {
    return [
      { label: 'Dashboard', path: '/admin' },
      { label: 'Categories', path: '/admin/categories' },
      { label: 'Criteria and Rubric', path: '/admin/criteria' },
      { label: 'Report History', path: '/admin/reports' },
      { label: 'Profile', path: '/admin/profile' },
    ];
  }
  return [
    { label: 'Dashboard', path: '/student' },
    { label: 'Submit Project', path: '/student/submit' },
    { label: 'My Submissions', path: '/student/submissions' },
    { label: 'Profile', path: '/student/profile' },
  ];
}

export default function App() {
  const [route, navigate] = useRoute();
  const [auth, setAuth] = useState(null);
  const [user, setUser] = useState(null);
  const [globalError, setGlobalError] = useState('');
  const [techStacks, setTechStacks] = useState([]);
  const [studentSubmissions, setStudentSubmissions] = useState([]);
  const [adminSubmissions, setAdminSubmissions] = useState([]);
  const [loadingApp, setLoadingApp] = useState(false);
  const [evaluatingId, setEvaluatingId] = useState(null);

  const token = auth?.access_token ?? '';
  const role = user?.role ?? auth?.role ?? null;
  const navItems = useMemo(() => buildNav(role), [role]);
  const { title, subtitle } = routeMeta(route, role);

  async function authedRequest(path, options = {}) {
    try {
      return await apiRequest(path, {
        ...options,
        token: options.token ?? token,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleLogout();
        throw new Error('Your session has expired. Please sign in again.');
      }
      throw err;
    }
  }

  async function refreshTechStacks() {
    const data = await apiRequest('/tech-stack/');
    setTechStacks(data);
    return data;
  }

  async function refreshStudentSubmissions(currentToken = token) {
    if (!currentToken) return [];
    const data = await authedRequest('/submission/mine', { token: currentToken });
    setStudentSubmissions(data);
    return data;
  }

  async function refreshAdminSubmissions(currentToken = token) {
    if (!currentToken) return [];
    const data = await authedRequest('/submission/all', { token: currentToken });
    setAdminSubmissions(data);
    return data;
  }

  async function bootstrap(currentToken = token, currentRole = role) {
    if (!currentToken || !currentRole) return;
    setLoadingApp(true);
    setGlobalError('');
    try {
      await refreshTechStacks();
      if (currentRole === 'admin') {
        await refreshAdminSubmissions(currentToken);
      } else {
        await refreshStudentSubmissions(currentToken);
      }
    } catch (err) {
      setGlobalError(err.message || 'Failed to load application data');
    } finally {
      setLoadingApp(false);
    }
  }

  useEffect(() => {
    if (!role) return;
    if (route === '/') {
      navigate(role === 'admin' ? '/admin' : '/student');
    }
  }, [route, role]);

  useEffect(() => {
    if (!token || !role) return;

    if (role === 'student' && (route === '/student' || route === '/student/submissions' || route === '/student/submit')) {
      refreshStudentSubmissions(token);
    }

    if (role === 'admin' && (route === '/admin' || route === '/admin/reports')) {
      refreshAdminSubmissions(token);
    }
  }, [route, role, token]);

  async function handleAuth(payload, isRegister = false) {
    if (isRegister) {
      await registerRequest(payload);
      return;
    }

    const loginData = await loginRequest(payload);
    const me = await apiRequest('/me', { token: loginData.access_token });
    const session = { ...loginData, ...me };
    setAuth(session);
    setUser(session);
    saveStoredAuth(session);
    await bootstrap(session.access_token, session.role);
    navigate(session.role === 'admin' ? '/admin' : '/student');
  }

  function handleLogout() {
    saveStoredAuth(null);
    setAuth(null);
    setUser(null);
    setTechStacks([]);
    setStudentSubmissions([]);
    setAdminSubmissions([]);
    navigate('/');
  }

  async function submitLink(payload) {
    return authedRequest('/submission/', {
      method: 'POST',
      body: payload,
    });
  }

  async function submitUpload(payload) {
    const formData = new FormData();
    formData.append('tech_stack_id', payload.tech_stack_id);
    if (payload.title) formData.append('title', payload.title);
    payload.project_files.forEach((file) => {
      formData.append('project_files', file);
      formData.append('project_relative_paths', file.webkitRelativePath || file.name);
    });
    payload.report_files.forEach((file) => {
      formData.append('report_files', file);
      formData.append('report_relative_paths', file.webkitRelativePath || file.name);
    });

    return authedRequest('/submission/upload', {
      method: 'POST',
      body: formData,
    });
  }

  async function fetchSubmission(submissionId, currentToken = token) {
    return authedRequest(`/submission/${submissionId}`, { token: currentToken });
  }

  async function fetchLatestEvaluation(submissionId, currentToken = token) {
    return authedRequest(`/evaluate/submission/${submissionId}/latest`, { token: currentToken });
  }

  async function fetchEvaluationHistory(submissionId, currentToken = token) {
    return authedRequest(`/evaluate/submission/${submissionId}/history`, { token: currentToken });
  }

  async function downloadEvaluationReport(submissionId, currentToken = token) {
    return downloadFile(
      `/evaluate/submission/${submissionId}/report.pdf`,
      `autoeval-report-submission-${submissionId}.pdf`,
      { token: currentToken },
    );
  }

  async function openAssignmentFile(techStackId, fileIndex, filename, currentToken = token) {
    return openFileInNewTab(
      `/tech-stack/${techStackId}/assignment-files/${fileIndex}/open`,
      { token: currentToken, filename },
    );
  }

  async function runEvaluation(submissionId, currentToken = token) {
    return authedRequest(`/evaluate/${submissionId}`, {
      method: 'POST',
      token: currentToken,
    });
  }

  async function handleAdminEvaluate(submissionId) {
    setEvaluatingId(submissionId);
    setGlobalError('');
    try {
      await runEvaluation(submissionId, token);
      await refreshAdminSubmissions(token);
      navigate(`/admin/submissions/${submissionId}`);
    } catch (err) {
      setGlobalError(err.message || 'Failed to run evaluation');
    } finally {
      setEvaluatingId(null);
    }
  }

  async function createTechStack(payload) {
    return authedRequest('/tech-stack/', {
      method: 'POST',
      body: payload,
    });
  }

  async function updateTechStack(techStackId, payload) {
    return authedRequest(`/tech-stack/${techStackId}`, {
      method: 'PATCH',
      body: payload,
    });
  }

  async function deleteTechStack(techStackId) {
    return authedRequest(`/tech-stack/${techStackId}`, {
      method: 'DELETE',
    });
  }

  async function uploadAssignmentFiles(techStackId, files) {
    const formData = new FormData();
    files.forEach((file) => {
      formData.append('assignment_files', file);
    });
    return authedRequest(`/tech-stack/${techStackId}/assignment-files`, {
      method: 'POST',
      body: formData,
    });
  }

  async function deleteAssignmentFile(techStackId, fileIndex) {
    return authedRequest(`/tech-stack/${techStackId}/assignment-files/${fileIndex}`, {
      method: 'DELETE',
    });
  }

  async function listCriteria(techStackId, currentToken = token) {
    return authedRequest(`/tech-stack/${techStackId}/criteria`, { token: currentToken });
  }

  async function createCriterion(techStackId, payload, currentToken = token) {
    return authedRequest(`/tech-stack/${techStackId}/criteria`, {
      method: 'POST',
      token: currentToken,
      body: payload,
    });
  }

  async function updateCriterion(criterionId, payload, currentToken = token) {
    return authedRequest(`/tech-stack/criteria/${criterionId}`, {
      method: 'PATCH',
      token: currentToken,
      body: payload,
    });
  }

  async function deleteCriterion(criterionId, currentToken = token) {
    return authedRequest(`/tech-stack/criteria/${criterionId}`, {
      method: 'DELETE',
      token: currentToken,
    });
  }

  async function deleteSubmission(submissionId, currentToken = token) {
    return authedRequest(`/submission/${submissionId}`, {
      method: 'DELETE',
      token: currentToken,
    });
  }

  async function approveSubmission(submissionId, currentToken = token) {
    return authedRequest(`/submission/${submissionId}/approve`, {
      method: 'PATCH',
      token: currentToken,
    });
  }

  async function updateProfile(payload, currentToken = token) {
    const updated = await authedRequest('/me', {
      method: 'PUT',
      token: currentToken,
      body: payload,
    });
    const nextSession = { ...auth, ...user, ...updated };
    setAuth(nextSession);
    setUser(nextSession);
    saveStoredAuth(nextSession);
    return nextSession;
  }

  if (!auth || !token || !role) {
    return <AuthPage onLogin={handleAuth} />;
  }

  const appDataError = globalError ? (
    <div className="mb-6 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{globalError}</div>
  ) : null;

  const currentPath = route.startsWith('/admin/submissions/')
    ? '/admin'
    : route.startsWith('/admin/criteria')
      ? '/admin/criteria'
      : route.startsWith('/admin/reports')
        ? '/admin/reports'
      : route.startsWith('/student/submissions/')
        ? '/student/submissions'
        : route;

  let content = null;
  if (loadingApp) {
    content = <div className="rounded-[24px] bg-white p-8 shadow-soft text-sm text-slate-500">Loading workspace...</div>;
  } else if (role === 'student') {
    if (route === '/student' || route === '/') {
      content = (
        <StudentDashboardRealPage
          submissions={studentSubmissions}
          techStacks={techStacks}
          onNavigate={navigate}
          onDownloadReport={(submissionId) => downloadEvaluationReport(submissionId, token)}
        />
      );
    } else if (route === '/student/submit') {
      content = (
        <StudentSubmitRealPage
          techStacks={techStacks}
          submissions={studentSubmissions}
          onRefresh={() => refreshStudentSubmissions(token)}
          onNavigate={navigate}
          submitLink={submitLink}
          submitUpload={submitUpload}
          startEvaluation={(submissionId) => runEvaluation(submissionId, token)}
          openAssignmentFile={(techStackId, fileIndex, filename) => openAssignmentFile(techStackId, fileIndex, filename, token)}
        />
      );
    } else if (route === '/student/submissions') {
      content = (
        <StudentSubmissionsRealPage
          submissions={studentSubmissions}
          onNavigate={navigate}
          onRefresh={() => refreshStudentSubmissions(token)}
          onDelete={async (submissionId) => {
            await deleteSubmission(submissionId, token);
            await refreshStudentSubmissions(token);
          }}
          onEvaluate={async (submissionId) => {
            await runEvaluation(submissionId, token);
            await refreshStudentSubmissions(token);
          }}
          onDownloadReport={(submissionId) => downloadEvaluationReport(submissionId, token)}
        />
      );
    } else if (route === '/student/profile') {
      content = (
        <ProfileSettingsPage
          user={user}
          updateProfile={updateProfile}
          onProfileUpdated={(nextUser) => {
            setUser(nextUser);
          }}
        />
      );
    } else if (route.startsWith('/student/submissions/')) {
      const submissionId = route.split('/').pop();
      content = (
        <SubmissionDetailRealPage
          submissionId={submissionId}
          token={token}
          role={role}
          fetchSubmission={fetchSubmission}
          fetchLatestEvaluation={fetchLatestEvaluation}
          fetchEvaluationHistory={fetchEvaluationHistory}
          downloadEvaluationReport={downloadEvaluationReport}
          runEvaluation={runEvaluation}
          deleteSubmission={deleteSubmission}
          onDeleted={async () => {
            await refreshStudentSubmissions(token);
            navigate('/student/submissions');
          }}
        />
      );
    }
  } else if (role === 'admin') {
    if (route === '/admin' || route === '/') {
      content = (
        <AdminDashboardRealPage
          submissions={adminSubmissions}
          onNavigate={navigate}
          onEvaluate={handleAdminEvaluate}
          evaluatingId={evaluatingId}
          onApprove={async (submissionId) => {
            await approveSubmission(submissionId, token);
            await refreshAdminSubmissions(token);
          }}
          onDownloadReport={(submissionId) => downloadEvaluationReport(submissionId, token)}
        />
      );
    } else if (route === '/admin/categories') {
      content = (
        <AdminCategoriesRealPage
          techStacks={techStacks}
          createTechStack={createTechStack}
          updateTechStack={updateTechStack}
          deleteTechStack={deleteTechStack}
          uploadAssignmentFiles={uploadAssignmentFiles}
          deleteAssignmentFile={deleteAssignmentFile}
          onRefresh={() => refreshTechStacks()}
          onNavigate={navigate}
        />
      );
    } else if (route === '/admin/criteria' || route.startsWith('/admin/criteria/')) {
      const selectedId = route.startsWith('/admin/criteria/') ? route.split('/').pop() : '';
      content = (
        <AdminCriteriaRealPage
          techStacks={techStacks}
          routeTechStackId={selectedId}
          listCriteria={listCriteria}
          createCriterion={createCriterion}
          updateCriterion={updateCriterion}
          deleteCriterion={deleteCriterion}
          token={token}
          onNavigate={navigate}
        />
      );
    } else if (route === '/admin/reports') {
      content = (
        <AdminReportsRealPage
          submissions={adminSubmissions}
          token={token}
          fetchLatestEvaluation={fetchLatestEvaluation}
          onApprove={async (submissionId) => {
            await approveSubmission(submissionId, token);
            await refreshAdminSubmissions(token);
          }}
          onDownloadReport={(submissionId) => downloadEvaluationReport(submissionId, token)}
          onNavigate={navigate}
        />
      );
    } else if (route === '/admin/profile') {
      content = (
        <ProfileSettingsPage
          user={user}
          updateProfile={updateProfile}
          onProfileUpdated={(nextUser) => {
            setUser(nextUser);
          }}
        />
      );
    } else if (route.startsWith('/admin/submissions/')) {
      const submissionId = route.split('/').pop();
      content = (
        <SubmissionDetailRealPage
          submissionId={submissionId}
          token={token}
          role={role}
          fetchSubmission={fetchSubmission}
          fetchLatestEvaluation={fetchLatestEvaluation}
          fetchEvaluationHistory={fetchEvaluationHistory}
          downloadEvaluationReport={downloadEvaluationReport}
          approveSubmission={approveSubmission}
          runEvaluation={runEvaluation}
        />
      );
    }
  }

  if (!content) {
    content = (
      <div className="rounded-[24px] bg-white p-8 shadow-soft">
        <div className="text-lg font-semibold text-ink">Page not found</div>
        <button
          type="button"
          onClick={() => navigate(role === 'admin' ? '/admin' : '/student')}
          className="mt-4 rounded-xl border border-primary/20 px-4 py-2 text-sm font-semibold text-primary transition hover:bg-primary/5"
        >
          Go to dashboard
        </button>
      </div>
    );
  }

  return (
    <AppShell
      title={title}
      subtitle={subtitle}
      navItems={navItems}
      currentPath={currentPath}
      onNavigate={navigate}
      onLogout={handleLogout}
      user={user}
    >
      {appDataError}
      {content}
    </AppShell>
  );
}
