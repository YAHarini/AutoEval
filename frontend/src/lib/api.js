const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export async function apiRequest(path, options = {}) {
  const { token, body, headers, ...rest } = options;
  const requestHeaders = new Headers(headers ?? {});

  const requestInit = {
    ...rest,
    headers: requestHeaders,
  };

  if (token) {
    requestHeaders.set('Authorization', `Bearer ${token}`);
  }

  if (body instanceof FormData) {
    requestInit.body = body;
  } else if (body !== undefined) {
    requestHeaders.set('Content-Type', 'application/json');
    requestInit.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, requestInit);
  } catch (err) {
    throw new ApiError(
      `Cannot reach backend API at ${API_BASE_URL}. Please make sure the FastAPI server is running.`,
      0,
      err.message,
    );
  }
  const contentType = response.headers.get('content-type') ?? '';

  let payload = null;
  if (contentType.includes('application/json')) {
    payload = await response.json();
  } else {
    payload = await response.text();
  }

  if (!response.ok) {
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : payload;
    throw new ApiError(detail || 'Request failed', response.status, detail);
  }

  return payload;
}

export async function downloadFile(path, filename, options = {}) {
  const { token, headers, ...rest } = options;
  const requestHeaders = new Headers(headers ?? {});

  if (token) {
    requestHeaders.set('Authorization', `Bearer ${token}`);
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers: requestHeaders,
    });
  } catch (err) {
    throw new ApiError(
      `Cannot reach backend API at ${API_BASE_URL}. Please make sure the FastAPI server is running.`,
      0,
      err.message,
    );
  }

  if (!response.ok) {
    const contentType = response.headers.get('content-type') ?? '';
    const payload = contentType.includes('application/json') ? await response.json() : await response.text();
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : payload;
    throw new ApiError(detail || 'Download failed', response.status, detail);
  }

  const blob = await response.blob();
  const objectUrl = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(objectUrl);
}

export async function openFileInNewTab(path, options = {}) {
  const { token, headers, ...rest } = options;
  const requestHeaders = new Headers(headers ?? {});
  const targetWindow = window.open('', '_blank');

  if (token) {
    requestHeaders.set('Authorization', `Bearer ${token}`);
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers: requestHeaders,
    });
  } catch (err) {
    targetWindow?.close();
    throw new ApiError(
      `Cannot reach backend API at ${API_BASE_URL}. Please make sure the FastAPI server is running.`,
      0,
      err.message,
    );
  }

  if (!response.ok) {
    targetWindow?.close();
    const contentType = response.headers.get('content-type') ?? '';
    const payload = contentType.includes('application/json') ? await response.json() : await response.text();
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : payload;
    throw new ApiError(detail || 'File could not be opened', response.status, detail);
  }

  const blob = await response.blob();
  const objectUrl = window.URL.createObjectURL(blob);
  if (targetWindow) {
    targetWindow.location.href = objectUrl;
  } else {
    window.open(objectUrl, '_blank', 'noopener,noreferrer');
  }
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 60_000);
}

export { API_BASE_URL };
