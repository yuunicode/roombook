import { useCallback, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  createCompanyUser,
  deleteCompanyUser,
  getNotice,
  listManagedUsers,
  purgeCompanyUser,
  reactivateCompanyUser,
  setUserAdmin,
  updateCompanyUser,
  updateNotice,
  type ManagedUserDto,
} from '../api';
import { useAppState } from '../stores';

const DEPARTMENT_OPTIONS = ['컨설팅', 'R&D센터', '사업본부'] as const;
const USER_GRID_COLUMNS = '110px 110px minmax(180px, 1fr) 100px 80px 80px 290px';

type SortKey = 'id' | 'name' | 'email' | 'department' | 'admin' | 'active';
type SortState = { key: SortKey; direction: 'asc' | 'desc' };

const SORTABLE_COLUMNS: Array<{ key: SortKey; label: string }> = [
  { key: 'id', label: 'ID' },
  { key: 'name', label: '이름' },
  { key: 'email', label: '이메일' },
  { key: 'department', label: '부서' },
  { key: 'admin', label: '권한' },
  { key: 'active', label: '상태' },
];

const byName = (a: ManagedUserDto, b: ManagedUserDto) => a.name.localeCompare(b.name, 'ko');
// 같은 값이면 이름순으로 이어서 정렬한다(예: 부서순 → 부서 안에서 가나다순).
const COMPARATORS: Record<SortKey, (a: ManagedUserDto, b: ManagedUserDto) => number> = {
  id: (a, b) => a.id.localeCompare(b.id),
  name: byName,
  email: (a, b) => a.email.localeCompare(b.email),
  department: (a, b) => a.department.localeCompare(b.department, 'ko') || byName(a, b),
  admin: (a, b) => Number(b.is_admin) - Number(a.is_admin) || byName(a, b),
  active: (a, b) => Number(b.is_active) - Number(a.is_active) || byName(a, b),
};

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

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

type EditDraft = { id: string; name: string; department: string };

function AdminPage() {
  const navigate = useNavigate();
  const { isLoggedIn, isCurrentUserAdmin, currentUser, reloadUsers } = useAppState();

  const [managedUsers, setManagedUsers] = useState<ManagedUserDto[]>([]);
  const [newUser, setNewUser] = useState({ id: '', name: '', department: 'R&D센터' });
  const [searchQuery, setSearchQuery] = useState('');
  const [showInactive, setShowInactive] = useState(false);
  const [sort, setSort] = useState<SortState>({ key: 'name', direction: 'asc' });
  const [editDraft, setEditDraft] = useState<EditDraft | null>(null);
  const [noticeDraft, setNoticeDraft] = useState('');
  const [savedNotice, setSavedNotice] = useState('');

  const loadAll = useCallback(async () => {
    try {
      setManagedUsers(await listManagedUsers());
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
    const compare = COMPARATORS[sort.key];
    const sign = sort.direction === 'asc' ? 1 : -1;
    return managedUsers
      .filter(
        (user) =>
          (showInactive || user.is_active) &&
          (!keyword ||
            user.id.toLowerCase().includes(keyword) ||
            user.name.toLowerCase().includes(keyword) ||
            user.email.toLowerCase().includes(keyword) ||
            user.department.toLowerCase().includes(keyword))
      )
      .sort((a, b) => sign * compare(a, b));
  }, [managedUsers, searchQuery, showInactive, sort]);

  // 같은 열을 다시 누르면 오름차순/내림차순이 바뀐다.
  const toggleSort = (key: SortKey) =>
    setSort((prev) =>
      prev.key === key
        ? { key, direction: prev.direction === 'asc' ? 'desc' : 'asc' }
        : { key, direction: 'asc' }
    );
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
    const id = newUser.id.trim();
    const confirmed = window.confirm(
      `아래 내용으로 사용자를 등록할까요?\n\n` +
        `ID: ${id}\n이름: ${newUser.name.trim()}\n부서: ${newUser.department}\n` +
        `이메일: ${id.toLowerCase()}@ecminer.com\n초기 비밀번호: ecminer\n\n` +
        `등록하면 이 이메일로 Roombook 합류 안내 메일이 자동 발송됩니다.`
    );
    if (!confirmed) return;
    let welcomeMailSent = false;
    const ok = await runUserAction(async () => {
      const created = await createCompanyUser(newUser);
      welcomeMailSent = Boolean(created.welcome_mail_sent);
    }, '사용자 등록에 실패했습니다.');
    if (!ok) return;
    setNewUser({ id: '', name: '', department: newUser.department });
    alert(
      welcomeMailSent
        ? `${newUser.name.trim()}님을 등록하고 ${id.toLowerCase()}@ecminer.com으로 합류 안내 메일을 보냈습니다.`
        : `${newUser.name.trim()}님을 등록했지만 안내 메일 발송에 실패했습니다.\n로그인 이메일(${id.toLowerCase()}@ecminer.com)과 초기 비밀번호(ecminer)를 직접 안내해 주세요.`
    );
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

  const handlePurge = async (user: ManagedUserDto) => {
    const ok = window.confirm(
      `${user.name}(${user.id}) 계정을 영구 삭제하시겠습니까?\n잘못 등록한 계정 정리용이며 되돌릴 수 없습니다.\n예약 기록이 있는 사용자는 삭제되지 않으니 비활성화를 사용하세요.`
    );
    if (!ok) return;
    await runUserAction(() => purgeCompanyUser(user.id), '삭제에 실패했습니다.');
  };

  const handleReactivate = async (user: ManagedUserDto) => {
    await runUserAction(() => reactivateCompanyUser(user.id), '활성화에 실패했습니다.');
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
          <h3 style={sectionTitleStyle}>사용자 등록</h3>
          <p style={helpTextStyle}>
            ID는 하이웍스 메일 아이디를 입력하세요(이메일은 ID@ecminer.com, 초기 비밀번호는
            ecminer). 등록하면 해당 하이웍스 메일로 로그인 방법과 초기 비밀번호가 담긴 합류 안내
            메일이 자동으로 발송되니, 따로 안내하지 않아도 됩니다.
          </p>
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(3, minmax(0, 1fr)) auto',
              gap: '8px',
              marginBottom: 0,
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
        </div>

        <div style={{ ...cardStyle, display: 'flex', flexDirection: 'column' }}>
          <h3 style={sectionTitleStyle}>사용자 관리</h3>
          <p style={helpTextStyle}>
            머리글을 누르면 정렬됩니다. 관리자는 최소 1명 이상 유지되어야 하고, 삭제는 예약 기록이
            없는 계정만 가능합니다(그 외에는 비활성화).
          </p>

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
            <div style={{ minWidth: '980px' }}>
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
                {SORTABLE_COLUMNS.map((column) => {
                  const isActive = sort.key === column.key;
                  return (
                    <button
                      key={column.key}
                      type="button"
                      className={`admin-sort-header${isActive ? ' is-active' : ''}`}
                      aria-sort={
                        isActive ? (sort.direction === 'asc' ? 'ascending' : 'descending') : 'none'
                      }
                      onClick={() => toggleSort(column.key)}
                    >
                      {column.label}
                      <span className="admin-sort-icon" aria-hidden="true">
                        {isActive ? (sort.direction === 'asc' ? '▲' : '▼') : '↕'}
                      </span>
                    </button>
                  );
                })}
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
                            style={{ ...smallButtonStyle, color: '#e5484d' }}
                            disabled={isSelf}
                            onClick={() => {
                              void handleDeactivate(user);
                            }}
                          >
                            비활성화
                          </button>
                          <button
                            className="nav-menu-item"
                            style={{ ...smallButtonStyle, color: '#c4363b', fontWeight: 700 }}
                            disabled={isSelf}
                            title="잘못 등록한 계정 영구 삭제 (예약 기록이 없을 때만)"
                            onClick={() => {
                              void handlePurge(user);
                            }}
                          >
                            삭제
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            className="nav-menu-item"
                            style={{ ...smallButtonStyle, color: 'var(--accent)' }}
                            onClick={() => {
                              void handleReactivate(user);
                            }}
                          >
                            다시 활성화
                          </button>
                          <button
                            className="nav-menu-item"
                            style={{ ...smallButtonStyle, color: '#c4363b', fontWeight: 700 }}
                            title="잘못 등록한 계정 영구 삭제 (예약 기록이 없을 때만)"
                            onClick={() => {
                              void handlePurge(user);
                            }}
                          >
                            삭제
                          </button>
                        </>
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
