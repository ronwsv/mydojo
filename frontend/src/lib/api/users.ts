import { api } from './client';

// ---------------------------------------------------------------------------
// Tipos
// ---------------------------------------------------------------------------

export type UserRole = 'OWNER' | 'ADMIN' | 'TEACHER' | 'ACCOUNTANT';

export interface UserRead {
  id: number;
  email: string;
  full_name: string;
  phone: string | null;
  avatar_url: string | null;
  role: UserRole;
  tenant_id: number;
  is_active: boolean;
  last_login: string | null;
  created_at: string;
  updated_at: string;
}

export interface StaffCreateResponse extends UserRead {
  temp_password: string | null;
}

export interface StaffCreate {
  email: string;
  full_name: string;
  role: UserRole;
  phone?: string;
  password?: string;
}

export interface StaffUpdate {
  full_name?: string;
  phone?: string;
  avatar_url?: string;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface PasswordResetResponse {
  user_id: number;
  new_password: string;
}

export interface ListUsersParams {
  role?: UserRole;
  is_active?: boolean;
  skip?: number;
  limit?: number;
}

// ---------------------------------------------------------------------------
// Normalização — backend retorna role minúsculo, frontend usa maiúsculo
// ---------------------------------------------------------------------------

function norm(u: UserRead): UserRead {
  return { ...u, role: u.role.toUpperCase() as UserRole };
}

// Role para enviar ao backend: sempre minúsculo
function roleToBackend(role: UserRole): string {
  return role.toLowerCase();
}

// ---------------------------------------------------------------------------
// Funções de API
// ---------------------------------------------------------------------------

export async function listUsers(params: ListUsersParams = {}): Promise<UserRead[]> {
  const qs = new URLSearchParams();
  if (params.role)                    qs.set('role', roleToBackend(params.role));
  if (params.is_active !== undefined) qs.set('is_active', String(params.is_active));
  if (params.skip)                    qs.set('skip', String(params.skip));
  if (params.limit)                   qs.set('limit', String(params.limit));
  const users = await api.get<UserRead[]>(`/api/v1/users/?${qs}`);
  return users.map(norm);
}

export const getUser = async (id: number): Promise<UserRead> =>
  norm(await api.get<UserRead>(`/api/v1/users/${id}`));

export const createUser = async (body: StaffCreate): Promise<StaffCreateResponse> => {
  const result = await api.post<StaffCreateResponse>('/api/v1/users/', {
    ...body,
    role: roleToBackend(body.role),
  });
  return norm(result) as StaffCreateResponse;
};

export const updateUser = async (id: number, body: StaffUpdate): Promise<UserRead> =>
  norm(await api.patch<UserRead>(`/api/v1/users/${id}`, body));

export const updateMyProfile = async (body: StaffUpdate): Promise<UserRead> =>
  norm(await api.patch<UserRead>('/api/v1/users/me', body));

export const changePassword = (body: ChangePasswordRequest) =>
  api.post<void>('/api/v1/users/me/change-password', body);

export const updateRole = async (id: number, role: UserRole): Promise<UserRead> =>
  norm(await api.patch<UserRead>(`/api/v1/users/${id}/role`, { role: roleToBackend(role) }));

export const deactivateUser = async (id: number): Promise<UserRead> =>
  norm(await api.post<UserRead>(`/api/v1/users/${id}/deactivate`, {}));

export const activateUser = async (id: number): Promise<UserRead> =>
  norm(await api.post<UserRead>(`/api/v1/users/${id}/activate`, {}));

export const resetPassword = (id: number) =>
  api.post<PasswordResetResponse>(`/api/v1/users/${id}/reset-password`, {});

// ---------------------------------------------------------------------------
// Labels
// ---------------------------------------------------------------------------

export const ROLE_LABELS: Record<UserRole, string> = {
  OWNER:     'Proprietário',
  ADMIN:     'Administrador',
  TEACHER:   'Professor',
  ACCOUNTANT: 'Contador',
};

export const ROLE_COLORS: Record<UserRole, string> = {
  OWNER:     'bg-purple-100 text-purple-700',
  ADMIN:     'bg-blue-100 text-blue-700',
  TEACHER:   'bg-emerald-100 text-emerald-700',
  ACCOUNTANT: 'bg-amber-100 text-amber-700',
};
