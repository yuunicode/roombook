import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  createCompanyUser,
  deleteCompanyUser,
  getNotice,
  issueTempPassword,
  listManagedUsers,
  listPasswordResetRequests,
  reactivateCompanyUser,
  setUserAdmin,
  updateCompanyUser,
  updateNotice,
  type ManagedUserDto,
  type PasswordResetRequestDto,
  type TempPasswordDto,
} from '../api';
import { useAppState } from '../stores';

const DEPARTMENT_OPTIONS = ['컨설팅', 'R&D센터', '사업본부'] as const;
const USER_GRID_COLUMNS = '110px 110px minmax(180px, 1fr) 100px 70px 70px 300px';

const cardStyle: CSSProperties = {
  background: '#fff',
  border: '1px solid var(--border)',
  borderRadius: '12px',
  padding: '14px',
};
const sectionTitleStyle: CSSProperties = { margin: '0 0 10px', fontSize: '14px' };
const helpTextStyle: CSSProperties = {
  margin: '0 0 10px',
  fontSize: '11px',
  color: 'var(--text-soft)',
};
const smallButtonStyle: CSSProperties = { height: '28px', padding: '0 8px', whiteSpace: 'nowrap' };

function formatKstDateTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '-';
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

type EditDraft = { id: string; name: string; department: string };

function AdminPage() {
  const navigate = useNavigate();
  const { isLoggedIn, isCurrentUserAdmin, currentUser, reloadUsers } = useAppState();

  const [managedUsers, setManagedUsers] = useState<ManagedUserDto[]>([]);
  const [resetRequests, setResetRequests] = useState<PasswordResetRequestDto[]>([]);
  const [issuedPassword, setIssuedPassword] = useState<TempPasswordDto | null>(null);
  const [newUser, setNewUser] = useState({ id: '', name: '', department: 'R&D센터' });
  const [searchQuery, setSearchQuery] = useState('');
  const [showInactive, setShowInactive] = useState(false);
  const [editDraft, setEditDraft] = useState<EditDraft | null>(null);
  const [noticeDraft, setNoticeDraft] = useState('');
  const [savedNotice, setSavedNotice] = useState('');

  const loadAll = useCallback(async () => {
    try {
      const [users, requests] = await Promise.all([
        listManagedUsers(),
        listPasswordResetRequests(),
      ]);
      setManagedUsers(users);
      setResetRequests(requests);
    } catch (error) {
      alert(errorMessage(error, '관리자 데이터를 불러오지 못했습니다.'));
    }
  }, []);

  useEffect(() => {
    if (!isLoggedIn || !isCurrentUserAdmin) return;
    void loadAll();
    getNotice()
      .then((notice) => {
        setNoticeDraft(notice.message);
        setSavedNotice(notice.message);
      })
      .catch(() => {
        // 안내 문구 조회 실패는 사용자 관리에 영향을 주지 않는다.
      });
  }, [isLoggedIn, isCurrentUserAdmin, loadAll]);

  const handleSaveNotice = async () => {
    try {
      const saved = await updateNotice(noticeDraft);
      setNoticeDraft(saved.message);
      setSavedNotice(saved.message);
      alert('안내 문구를 저장했습니다.');
    } catch (error) {
      alert(errorMessage(error, '안내 문구 저장에 실패했습니다.'));
    }
  };

  const visibleUsers = useMemo(() => {
    const keyword = searchQuery.trim().toLowerCase();
    return managedUsers.filter(
      (user) =>
        (showInactive || user.is_active) &&
        (!keyword ||
          user.id.toLowerCase().includes(keyword) ||
          user.name.toLowerCase().includes(keyword) ||
          user.email.toLowerCase().includes(keyword) ||
          user.department.toLowerCase().includes(keyword))
    );
  }, [managedUsers, searchQuery, showInactive]);
  const inactiveCount = useMemo(
    () => managedUsers.filter((user) => !user.is_active).length,
    [managedUsers]
  );

  // 사용자 변경 후 관리자 목록과 앱 전역 사용자 목록(참석자 자동완성 등)을 함께 갱신한다.
  const runUserAction = async (action: () => Promise<unknown>, fallback: string) => {
    try {
      await action();
      await Promise.all([loadAll(), reloadUsers()]);
      return true;
    } catch (error) {
      alert(errorMessage(error, fallback));
      return false;
    }
  };

  const handleCreateUser = async () => {
    if (!newUser.id.trim() || !newUser.name.trim()) {
      alert('ID와 이름을 입력해 주세요.');
      return;
    }
    const ok = await runUserAction(() => createCompanyUser(newUser), '사용자 등록에 실패했습니다.');
    if (ok) setNewUser({ id: '', name: '', department: newUser.department });
  };

  const handleSaveEdit = async () => {
    if (!editDraft) return;
    const ok = await runUserAction(
      () =>
        updateCompanyUser(editDraft.id, {
          name: editDraft.name,
          department: editDraft.department,
        }),
      '사용자 수정에 실패했습니다.'
    );
    if (ok) setEditDraft(null);
  };

  const handleToggleAdmin = async (user: ManagedUserDto) => {
    const message = user.is_admin
      ? `${user.name}님의 관리자 권한을 해제하시겠습니까?`
      : `${user.name}님을 관리자로 지정하시겠습니까?`;
    if (!window.confirm(message)) return;
    await runUserAction(() => setUserAdmin(user.id, !user.is_admin), '권한 변경에 실패했습니다.');
  };

  const handleDeactivate = async (user: ManagedUserDto) => {
    const ok = window.confirm(
      `${user.name}(${user.id}) 사용자를 비활성화하시겠습니까?\n비활성화하면 로그인할 수 없고 참석자 목록에서 빠집니다.`
    );
    if (!ok) return;
    await runUserAction(() => deleteCompanyUser(user.id), '비활성화에 실패했습니다.');
  };

  const handleReactivate = async (user: ManagedUserDto) => {
    await runUserAction(() => reactivateCompanyUser(user.id), '활성화에 실패했습니다.');
  };

  const handleIssueTempPassword = async (userId: string, userName: string) => {
    const ok = window.confirm(
      `${userName}(${userId}) 사용자에게 임시 비밀번호를 발급하시겠습니까?\n기존 비밀번호도 계속 사용할 수 있고, 임시 비밀번호로 로그인하면 비밀번호 변경이 강제됩니다.`
    );
    if (!ok) return;
    try {
      setIssuedPassword(await issueTempPassword(userId));
      await loadAll();
    } catch (error) {
      alert(errorMessage(error, '임시 비밀번호 발급에 실패했습니다.'));
    }
  };

  if (!isLoggedIn || !isCurrentUserAdmin) {
    return (
      <div className="empty-page-state">
        <h2 className="page-title">관리자만 접근할 수 있습니다</h2>
        <p className="page-subtitle">권한이 필요합니다.</p>
      </div>
    );
  }

  return (
    <div style={{ maxWidth: '1200px', margin: '0 auto', padding: '24px 0 40px' }}>
      <header
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: '16px',
        }}
      >
        <h1 className="page-title" style={{ margin: 0 }}>
          관리자 패널
        </h1>
        <button className="nav-menu-item" onClick={() => navigate('/')}>
          예약 화면으로
        </button>
      </header>

      <section style={{ display: 'grid', gap: '14px' }}>
        <div style={cardStyle}>
          <h3 style={sectionTitleStyle}>메인 화면 안내 문구</h3>
          <p style={helpTextStyle}>
            예약 화면 맨 위에 표시됩니다. 비우고 저장하면 안내가 숨겨집니다. 문구를 바꾸면 이전에
            닫았던 사용자에게도 다시 보입니다.
          </p>
          <textarea
            className="linear-input"
            style={{ width: '100%', minHeight: '72px', padding: '10px', resize: 'vertical' }}
            maxLength={1000}
            value={noticeDraft}
            onChange={(e) => setNoticeDraft(e.target.value)}
            placeholder="예: 시간표를 드래그해서 바로 예약을 추가할 수 있습니다."
          />
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '8px' }}>
            <button
              className="linear-primary-button"
              style={{ width: 'auto', padding: '0 14px', marginTop: 0 }}
              disabled={noticeDraft.trim() === savedNotice.trim()}
              onClick={() => {
                void handleSaveNotice();
              }}
            >
              저장
            </button>
          </div>
        </div>

        <div style={cardStyle}>
          <h3 style={sectionTitleStyle}>비밀번호 초기화 요청 ({resetRequests.length})</h3>
          <p style={helpTextStyle}>
            메일 발송에 실패한 비밀번호 분실 요청입니다. 임시 비밀번호를 발급해 본인에게 직접 전달해
            주세요. 요청이 없어도 아래 사용자 목록에서 누구에게나 발급할 수 있습니다.
          </p>
          {issuedPassword && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '10px',
                flexWrap: 'wrap',
                padding: '10px 12px',
                marginBottom: '10px',
                borderRadius: '8px',
                background: 'rgba(107, 129, 211, 0.08)',
                fontSize: '13px',
              }}
            >
              <span>
                {issuedPassword.name}({issuedPassword.user_id}) 임시 비밀번호:{' '}
                <b style={{ fontFamily: 'monospace', fontSize: '15px', userSelect: 'all' }}>
                  {issuedPassword.temp_password}
                </b>{' '}
                · {formatKstDateTime(issuedPassword.expires_at)}까지 유효 · 이 창을 닫으면 다시 볼
                수 없습니다
              </span>
              {window.isSecureContext && navigator.clipboard ? (
                <button
                  className="nav-menu-item"
                  style={smallButtonStyle}
                  onClick={() => {
                    void navigator.clipboard.writeText(issuedPassword.temp_password);
                  }}
                >
                  복사
                </button>
              ) : null}
              <button
                className="nav-menu-item"
                style={smallButtonStyle}
                onClick={() => setIssuedPassword(null)}
              >
                닫기
              </button>
            </div>
          )}
          {resetRequests.length === 0 ? (
            <p style={{ margin: 0, fontSize: '12px', color: 'var(--text-soft)' }}>
              대기 중인 요청이 없습니다.
            </p>
          ) : (
            resetRequests.map((item) => (
              <div
                key={item.id}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '120px 1fr 100px 110px auto',
                  gap: '8px',
                  padding: '8px 10px',
                  borderTop: '1px solid var(--border)',
                  alignItems: 'center',
                  fontSize: '12px',
                }}
              >
                <span>{item.name}</span>
                <span>{item.email}</span>
                <span>{item.department}</span>
                <span>{formatKstDateTime(item.requested_at)}</span>
                <button
                  className="linear-primary-button"
                  style={{ width: 'auto', padding: '0 12px', height: '28px', marginTop: 0 }}
                  onClick={() => {
                    void handleIssueTempPassword(item.id, item.name);
                  }}
                >
                  임시 비밀번호 발급
                </button>
              </div>
            ))
          )}
        </div>

        <div style={{ ...cardStyle, display: 'flex', flexDirection: 'column' }}>
          <h3 style={sectionTitleStyle}>사용자 관리</h3>
          <p style={helpTextStyle}>
            신규 사용자의 이메일은 ID@ecminer.com, 기본 비밀번호는 ecminer 입니다. 관리자는 최소 1명
            이상 유지되어야 합니다.
          </p>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(3, minmax(0, 1fr)) auto',
              gap: '8px',
              marginBottom: '12px',
            }}
          >
            <input
              className="linear-input"
              placeholder="ID (메일 아이디)"
              value={newUser.id}
              onChange={(e) => setNewUser((p) => ({ ...p, id: e.target.value }))}
            />
            <input
              className="linear-input"
              placeholder="이름"
              value={newUser.name}
              onChange={(e) => setNewUser((p) => ({ ...p, name: e.target.value }))}
            />
            <select
              className="linear-input"
              value={newUser.department}
              onChange={(e) => setNewUser((p) => ({ ...p, department: e.target.value }))}
            >
              {DEPARTMENT_OPTIONS.map((department) => (
                <option key={department} value={department}>
                  {department}
                </option>
              ))}
            </select>
            <button
              className="linear-primary-button"
              style={{ width: 'auto', padding: '0 14px', whiteSpace: 'nowrap', marginTop: 0 }}
              onClick={() => {
                void handleCreateUser();
              }}
            >
              사용자 등록
            </button>
          </div>

          <div style={{ display: 'flex', gap: '12px', alignItems: 'center', marginBottom: '10px' }}>
            <input
              className="linear-input"
              style={{ flex: 1 }}
              placeholder="ID / 이름 / 이메일 / 부서 검색"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <label style={{ fontSize: '12px', whiteSpace: 'nowrap', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={showInactive}
                onChange={(e) => setShowInactive(e.target.checked)}
                style={{ marginRight: '6px' }}
              />
              비활성 사용자 포함 ({inactiveCount})
            </label>
          </div>

          <div
            style={{ overflowX: 'auto', border: '1px solid var(--border)', borderRadius: '8px' }}
          >
            <div style={{ minWidth: '960px' }}>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: USER_GRID_COLUMNS,
                  gap: '8px',
                  padding: '8px 10px',
                  background: '#fafafb',
                  borderBottom: '1px solid var(--border)',
                  fontSize: '12px',
                  fontWeight: 700,
                  textAlign: 'center',
                }}
              >
                <span>ID</span>
                <span>이름</span>
                <span>이메일</span>
                <span>부서</span>
                <span>권한</span>
                <span>상태</span>
                <span>관리</span>
              </div>
              {visibleUsers.map((user) => {
                const isEditing = editDraft?.id === user.id;
                const isSelf = currentUser?.id === user.id;
                return (
                  <div
                    key={user.id}
                    style={{
                      display: 'grid',
                      gridTemplateColumns: USER_GRID_COLUMNS,
                      gap: '8px',
                      padding: '8px 10px',
                      borderBottom: '1px solid var(--border)',
                      alignItems: 'center',
                      fontSize: '12px',
                      textAlign: 'center',
                      opacity: user.is_active ? 1 : 0.55,
                    }}
                  >
                    <span>{user.id}</span>
                    {isEditing ? (
                      <input
                        className="linear-input"
                        style={{ height: '28px' }}
                        value={editDraft.name}
                        onChange={(e) =>
                          setEditDraft((prev) => (prev ? { ...prev, name: e.target.value } : prev))
                        }
                      />
                    ) : (
                      <span>{user.name}</span>
                    )}
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {user.email}
                    </span>
                    {isEditing ? (
                      <select
                        className="linear-input"
                        style={{ height: '28px' }}
                        value={editDraft.department}
                        onChange={(e) =>
                          setEditDraft((prev) =>
                            prev ? { ...prev, department: e.target.value } : prev
                          )
                        }
                      >
                        {DEPARTMENT_OPTIONS.map((department) => (
                          <option key={department} value={department}>
                            {department}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span>{user.department}</span>
                    )}
                    <span>{user.is_admin ? '관리자' : '-'}</span>
                    <span>{user.is_active ? '활성' : '비활성'}</span>
                    <div
                      style={{
                        display: 'flex',
                        gap: '4px',
                        justifyContent: 'flex-end',
                        flexWrap: 'wrap',
                      }}
                    >
                      {isEditing ? (
                        <>
                          <button
                            className="nav-menu-item"
                            style={{ ...smallButtonStyle, color: 'var(--accent)' }}
                            onClick={() => {
                              void handleSaveEdit();
                            }}
                          >
                            저장
                          </button>
                          <button
                            className="nav-menu-item"
                            style={smallButtonStyle}
                            onClick={() => setEditDraft(null)}
                          >
                            취소
                          </button>
                        </>
                      ) : user.is_active ? (
                        <>
                          <button
                            className="nav-menu-item"
                            style={smallButtonStyle}
                            onClick={() =>
                              setEditDraft({
                                id: user.id,
                                name: user.name,
                                department: user.department,
                              })
                            }
                          >
                            수정
                          </button>
                          <button
                            className="nav-menu-item"
                            style={smallButtonStyle}
                            disabled={isSelf}
                            onClick={() => {
                              void handleToggleAdmin(user);
                            }}
                          >
                            {user.is_admin ? '관리자 해제' : '관리자 지정'}
                          </button>
                          <button
                            className="nav-menu-item"
                            style={smallButtonStyle}
                            onClick={() => {
                              void handleIssueTempPassword(user.id, user.name);
                            }}
                          >
                            임시 비번
                          </button>
                          <button
                            className="nav-menu-item"
                            style={{ ...smallButtonStyle, color: '#e5484d' }}
                            disabled={isSelf}
                            onClick={() => {
                              void handleDeactivate(user);
                            }}
                          >
                            비활성화
                          </button>
                        </>
                      ) : (
                        <button
                          className="nav-menu-item"
                          style={{ ...smallButtonStyle, color: 'var(--accent)' }}
                          onClick={() => {
                            void handleReactivate(user);
                          }}
                        >
                          다시 활성화
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
              {visibleUsers.length === 0 && (
                <p style={{ padding: '16px', fontSize: '12px', color: 'var(--text-soft)' }}>
                  조건에 맞는 사용자가 없습니다.
                </p>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

export default AdminPage;
