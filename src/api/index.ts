type ApiErrorPayload = {
  error?: {
    code?: string;
    message?: string;
  };
};

export type UserDto = {
  id: string;
  name: string;
  email: string;
  department?: string;
  is_admin?: boolean;
  must_change_password?: boolean;
};

export type PasswordResetRequestDto = {
  id: string;
  name: string;
  email: string;
  department: string;
  requested_at: string;
};

export type TempPasswordDto = {
  user_id: string;
  name: string;
  temp_password: string;
  expires_at: string;
};

export type RoomDto = {
  id: string;
  name: string;
  capacity: number;
};

type AuthResponse = {
  user: UserDto;
};

type CreateUserPayload = {
  id: string;
  name: string;
  department: string;
};

type ChangePasswordPayload = {
  current_password: string;
  new_password: string;
};

export type ReservationDto = {
  id: string;
  room_id: string;
  room_name: string;
  title: string;
  start_at: string;
  end_at: string;
  purpose?: string | null;
  agenda_url?: string | null;
  description?: string | null;
  external_attendees?: string | null;
  agenda?: string | null;
  created_by?: {
    name: string;
    email: string;
  };
  attendees?: Array<{
    id: string;
    name: string;
    email: string;
  }>;
};

type ReservationUpsertPayload = {
  room_id?: string;
  title: string;
  start_at: string;
  end_at: string;
  attendees?: string[];
  external_attendees?: string;
  agenda?: string;
};

export type ReservationEventDto = {
  action: 'created' | 'updated' | 'deleted';
  reservation_id: string;
};

export type NoticeDto = {
  message: string;
  updated_by_name?: string | null;
  updated_at?: string | null;
};

export type ReleaseInfoDto = {
  current_version: string;
};

const API_BASE = '/api';

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    const fallbackMessage = `요청 실패 (${response.status})`;
    let message = fallbackMessage;
    try {
      const payload = (await response.json()) as ApiErrorPayload;
      message = payload.error?.message ?? fallbackMessage;
    } catch {
      message = fallbackMessage;
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function loginWithPassword(email: string, password: string): Promise<UserDto> {
  const result = await requestJson<AuthResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  return result.user;
}

export async function getCurrentUser(): Promise<UserDto> {
  const result = await requestJson<AuthResponse>('/auth/me', {
    method: 'GET',
  });
  return result.user;
}

export async function getReleaseInfo(): Promise<ReleaseInfoDto> {
  return requestJson<ReleaseInfoDto>('/release', {
    method: 'GET',
    cache: 'no-store',
  });
}

export async function logout(): Promise<void> {
  await requestJson<void>('/auth/logout', {
    method: 'POST',
  });
}

export async function createCompanyUser(payload: CreateUserPayload): Promise<UserDto> {
  return requestJson<UserDto>('/users', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function listCompanyUsers(): Promise<UserDto[]> {
  return requestJson<UserDto[]>('/users', {
    method: 'GET',
  });
}

export async function listRooms(): Promise<RoomDto[]> {
  return requestJson<RoomDto[]>('/rooms', {
    method: 'GET',
  });
}

export type ManagedUserDto = {
  id: string;
  name: string;
  email: string;
  department: string;
  is_admin: boolean;
  is_active: boolean;
};

export async function listManagedUsers(): Promise<ManagedUserDto[]> {
  return requestJson<ManagedUserDto[]>('/users/manage', { method: 'GET' });
}

export async function updateCompanyUser(
  userId: string,
  payload: { name?: string; department?: string }
): Promise<ManagedUserDto> {
  return requestJson<ManagedUserDto>(`/users/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function reactivateCompanyUser(userId: string): Promise<ManagedUserDto> {
  return requestJson<ManagedUserDto>(`/users/${encodeURIComponent(userId)}/reactivate`, {
    method: 'POST',
  });
}

export async function setUserAdmin(userId: string, isAdmin: boolean): Promise<UserDto> {
  return requestJson<UserDto>(`/users/${encodeURIComponent(userId)}/admin`, {
    method: 'PATCH',
    body: JSON.stringify({ is_admin: isAdmin }),
  });
}

export async function deleteCompanyUser(userId: string): Promise<void> {
  await requestJson<void>(`/users/${encodeURIComponent(userId)}`, {
    method: 'DELETE',
  });
}

export async function requestPasswordReset(email: string): Promise<void> {
  await requestJson<{ ok: boolean }>('/auth/password-reset', {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}

export async function listPasswordResetRequests(): Promise<PasswordResetRequestDto[]> {
  return requestJson<PasswordResetRequestDto[]>('/users/password-reset-requests', {
    method: 'GET',
  });
}

export async function issueTempPassword(userId: string): Promise<TempPasswordDto> {
  return requestJson<TempPasswordDto>(`/users/${encodeURIComponent(userId)}/temp-password`, {
    method: 'POST',
  });
}

export async function changePassword(payload: ChangePasswordPayload): Promise<UserDto> {
  const result = await requestJson<AuthResponse>('/auth/change-password', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return result.user;
}

export async function listReservations(): Promise<ReservationDto[]> {
  return requestJson<ReservationDto[]>('/reservations', {
    method: 'GET',
  });
}

export async function createReservation(
  payload: ReservationUpsertPayload
): Promise<ReservationDto> {
  return requestJson<ReservationDto>('/reservations', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateReservation(
  reservationId: string,
  payload: ReservationUpsertPayload
): Promise<ReservationDto> {
  return requestJson<ReservationDto>(`/reservations/${reservationId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export async function deleteReservation(reservationId: string): Promise<void> {
  await requestJson<void>(`/reservations/${reservationId}`, {
    method: 'DELETE',
  });
}

export function openReservationEvents(): EventSource {
  return new EventSource(`${API_BASE}/reservations/events`, { withCredentials: true });
}

export async function getNotice(): Promise<NoticeDto> {
  return requestJson<NoticeDto>('/notice', { method: 'GET' });
}

export async function updateNotice(message: string): Promise<NoticeDto> {
  return requestJson<NoticeDto>('/notice', {
    method: 'PUT',
    body: JSON.stringify({ message }),
  });
}
