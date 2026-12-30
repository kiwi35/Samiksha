// Small fetch helpers. Failures come back as readable messages.
export async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error('Samiksha is not running. Start it again with: python App/run.py');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${response.status})`);
  }
  return response.json();
}

export const post = (path, body = {}) => api(path, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

// Query string that leaves out empty values
export const params = (object) => new URLSearchParams(
  Object.entries(object).filter(([, value]) => value !== '' && value != null && value !== false),
).toString();
