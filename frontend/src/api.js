const API_BASE = '/api/v1';

async function fetchApi(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });

  if (!response.ok) {
    let errorMsg = 'An error occurred';
    try {
      const errorData = await response.json();
      errorMsg = errorData.detail || errorData.message || errorMsg;
    } catch (e) {
      // Ignored
    }
    throw new Error(errorMsg);
  }

  // Handle 204 No Content
  if (response.status === 204) return null;
  return response.json();
}

export async function createResource(data) {
  return fetchApi('/resources', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function listResources() {
  return fetchApi('/resources');
}

export async function getResource(id) {
  return fetchApi(`/resources/${id}`);
}

export async function deleteResource(id) {
  return fetchApi(`/resources/${id}`, { method: 'DELETE' });
}

export async function validateResource(id) {
  return fetchApi(`/resources/${id}/validate`, { method: 'POST' });
}

export async function scanResource(id, scanRequest) {
  return fetchApi(`/resources/${id}/scan`, {
    method: 'POST',
    body: JSON.stringify(scanRequest),
  });
}

export async function getScanHistory(id) {
  return fetchApi(`/resources/${id}/scans`);
}

export async function checkHealth() {
  const res = await fetch('/health');
  if (!res.ok) throw new Error('Health check failed');
  return res.json();
}

export async function getConfig() {
  return fetchApi('/config');
}
