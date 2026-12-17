import type { ApiError } from '@/types';
import { getCookie } from '@/utils/cn';

const API_BASE = '/api/v1';

// Kept strictly in memory — never in localStorage
let accessToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

class ApiClient {
  private businessId: string | null = null;

  setBusinessId(id: string | null) {
    this.businessId = id;
  }

  getBusinessId(): string | null {
    return this.businessId;
  }

  private async request<T>(
    method: string,
    path: string,
    body?: unknown,
    isFormData = false
  ): Promise<T> {
    const headers: Record<string, string> = {};
    if (!isFormData) {
      headers['Content-Type'] = 'application/json';
    }
    if (accessToken) {
      headers['Authorization'] = `Bearer ${accessToken}`;
    }
    if (this.businessId) {
      headers['X-Business-ID'] = this.businessId;
    }
    const csrf = getCookie('csrf_token');
    if (csrf && method !== 'GET') {
      headers['X-CSRF-Token'] = csrf;
    }

    const encodedBody =
      body === undefined ? undefined : isFormData ? (body as BodyInit) : JSON.stringify(body);

    let response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      credentials: 'include',
      body: encodedBody,
    });

    if (response.status === 401 && accessToken && !path.startsWith('/auth/')) {
      const newToken = await this.refresh();
      if (newToken) {
        headers['Authorization'] = `Bearer ${newToken}`;
        response = await fetch(`${API_BASE}${path}`, {
          method,
          headers,
          credentials: 'include',
          body: encodedBody,
        });
      }
    }

    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      const error: ApiError = data.error || {
        code: 'UNKNOWN_ERROR',
        message: response.statusText || 'Request failed',
      };
      throw error;
    }

    return response.json() as Promise<T>;
  }

  async refresh(): Promise<string | null> {
    if (refreshPromise) return refreshPromise;
    refreshPromise = (async () => {
      try {
        const csrf = getCookie('csrf_token');
        const headers: Record<string, string> = { 'Content-Type': 'application/json' };
        if (csrf) headers['X-CSRF-Token'] = csrf;

        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: 'POST',
          credentials: 'include',
          headers,
        });
        if (!res.ok) {
          setAccessToken(null);
          return null;
        }
        const data = (await res.json()) as { access_token: string };
        setAccessToken(data.access_token);
        return data.access_token;
      } catch {
        setAccessToken(null);
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
    return refreshPromise;
  }

  get<T>(path: string): Promise<T> {
    return this.request<T>('GET', path);
  }

  post<T>(path: string, body?: unknown): Promise<T> {
    return this.request<T>('POST', path, body);
  }

  put<T>(path: string, body?: unknown): Promise<T> {
    return this.request<T>('PUT', path, body);
  }

  patch<T>(path: string, body?: unknown): Promise<T> {
    return this.request<T>('PATCH', path, body);
  }

  upload<T>(path: string, formData: FormData): Promise<T> {
    return this.request<T>('POST', path, formData, true);
  }

  delete<T>(path: string): Promise<T> {
    return this.request<T>('DELETE', path);
  }
}

export const api = new ApiClient();
