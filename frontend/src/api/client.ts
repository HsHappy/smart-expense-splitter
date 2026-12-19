import {
  ExpenseCreateRequest,
  ExpenseDraft,
  ExpenseResponse,
  ExpenseUpdateRequest,
  GroupBalancesResponse,
  GroupInviteResponse,
  GroupResponse,
  SettlementCreateRequest,
  SettlementResponse,
  UserResponse,
} from '../types/api';

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

const TOKEN_KEY = 'smart_expense_token';

export const getStoredToken = (): string | null => {
  return localStorage.getItem(TOKEN_KEY);
};

export const setStoredToken = (token: string): void => {
  localStorage.setItem(TOKEN_KEY, token);
};

export const removeStoredToken = (): void => {
  localStorage.removeItem(TOKEN_KEY);
};

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});

  if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`/api/v1${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let errorDetail = `Request failed with status ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data.detail === 'string') {
        errorDetail = data.detail;
      } else if (Array.isArray(data.detail)) {
        errorDetail = data.detail.map((d: { msg?: string }) => d.msg || '').join(', ');
      }
    } catch {
      // Body not JSON
    }
    throw new ApiError(response.status, errorDetail);
  }

  if (response.status === 204) {
    return {} as T;
  }

  return response.json();
}

export const api = {
  auth: {
    register: (payload: { email: string; display_name: string; password: string }) =>
      request<UserResponse>('/auth/register', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),

    login: async (payload: { email: string; password: string }) => {
      const res = await request<{ access_token: string; token_type: string }>('/auth/login', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setStoredToken(res.access_token);
      return res;
    },

    getMe: () => request<UserResponse>('/auth/me'),

    logout: () => {
      removeStoredToken();
    },
  },

  groups: {
    list: () => request<GroupResponse[]>('/groups'),

    create: (name: string) =>
      request<GroupResponse>('/groups', {
        method: 'POST',
        body: JSON.stringify({ name }),
      }),

    get: (groupId: number) => request<GroupResponse>(`/groups/${groupId}`),

    join: (code: string) =>
      request<GroupResponse>('/groups/join', {
        method: 'POST',
        body: JSON.stringify({ code }),
      }),

    createInvite: (groupId: number, expiresInDays = 7) =>
      request<GroupInviteResponse>(`/groups/${groupId}/invites`, {
        method: 'POST',
        body: JSON.stringify({ expires_in_days: expiresInDays }),
      }),

    leave: (groupId: number) =>
      request<void>(`/groups/${groupId}/members/me`, {
        method: 'DELETE',
      }),
  },

  expenses: {
    create: (groupId: number, payload: ExpenseCreateRequest) =>
      request<ExpenseResponse>(`/groups/${groupId}/expenses`, {
        method: 'POST',
        body: JSON.stringify(payload),
      }),

    parse: (groupId: number, text: string) =>
      request<ExpenseDraft>(`/groups/${groupId}/expenses/parse`, {
        method: 'POST',
        body: JSON.stringify({ text }),
      }),

    list: (groupId: number) => request<ExpenseResponse[]>(`/groups/${groupId}/expenses`),

    reverse: (groupId: number, expenseId: number) =>
      request<ExpenseResponse>(`/groups/${groupId}/expenses/${expenseId}/reverse`, {
        method: 'POST',
      }),

    update: (groupId: number, expenseId: number, payload: ExpenseUpdateRequest) =>
      request<ExpenseResponse>(`/groups/${groupId}/expenses/${expenseId}`, {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),

    getBalances: (groupId: number) =>
      request<GroupBalancesResponse>(`/groups/${groupId}/balances`),
  },

  settlements: {
    create: (groupId: number, payload: SettlementCreateRequest) =>
      request<SettlementResponse>(`/groups/${groupId}/settlements`, {
        method: 'POST',
        body: JSON.stringify(payload),
      }),

    list: (groupId: number) => request<SettlementResponse[]>(`/groups/${groupId}/settlements`),

    confirm: (groupId: number, settlementId: number) =>
      request<SettlementResponse>(`/groups/${groupId}/settlements/${settlementId}/confirm`, {
        method: 'POST',
      }),

    reject: (groupId: number, settlementId: number) =>
      request<SettlementResponse>(`/groups/${groupId}/settlements/${settlementId}/reject`, {
        method: 'POST',
      }),

    cancel: (groupId: number, settlementId: number) =>
      request<SettlementResponse>(`/groups/${groupId}/settlements/${settlementId}/cancel`, {
        method: 'POST',
      }),
  },
};
