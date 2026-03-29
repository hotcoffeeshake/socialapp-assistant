type JsonRecord = Record<string, unknown>;
const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

function toApiUrl(url: string): string {
  if (/^https?:\/\//.test(url)) {
    return url;
  }
  return `${apiBaseUrl}${url}`;
}

async function parseResponse<T>(response: Response): Promise<T> {
  const contentType = response.headers?.get?.('content-type') || 'application/json';
  if (!contentType.includes('application/json')) {
    const body = await response.text();
    throw new Error(`Expected JSON from ${response.url}, got ${contentType || 'unknown'}: ${body.slice(0, 80)}`);
  }

  const payload = (await response.json()) as JsonRecord;
  if (!response.ok) {
    throw new Error(String(payload.detail ?? 'Request failed'));
  }
  return payload as T;
}

export async function getJson<T>(url: string): Promise<T> {
  return parseResponse<T>(await fetch(toApiUrl(url), { headers: { Accept: 'application/json' } }));
}

export async function sendJson<T>(url: string, method: 'POST' | 'PUT' | 'DELETE', body?: unknown): Promise<T> {
  return parseResponse<T>(
    await fetch(toApiUrl(url), {
      method,
      headers: body ? { 'Content-Type': 'application/json', Accept: 'application/json' } : { Accept: 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    }),
  );
}

export async function sendForm<T>(url: string, formData: FormData): Promise<T> {
  return parseResponse<T>(
    await fetch(toApiUrl(url), {
      method: 'POST',
      headers: { Accept: 'application/json' },
      body: formData,
    }),
  );
}
