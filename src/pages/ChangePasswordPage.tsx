import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAppState } from '../stores';
import brandMark from '../brand-mark.svg';

function ChangePasswordPage() {
  const navigate = useNavigate();
  const { isLoggedIn, mustChangePassword, changePassword } = useAppState();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSuccess, setIsSuccess] = useState(false);

  useEffect(() => {
    if (!isLoggedIn) navigate('/login');
  }, [isLoggedIn, navigate]);

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentPassword.trim() || !newPassword.trim() || !confirmPassword.trim()) {
      setErrorMessage('모든 필드를 입력해 주세요.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMessage('새 비밀번호가 일치하지 않습니다.');
      return;
    }
    if (newPassword.length < 4) {
      setErrorMessage('새 비밀번호는 4자 이상이어야 합니다.');
      return;
    }
    if (newPassword === currentPassword) {
      setErrorMessage('현재 비밀번호와 다른 비밀번호를 입력해 주세요.');
      return;
    }
    setIsSubmitting(true);
    setErrorMessage('');
    try {
      await changePassword(currentPassword, newPassword);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '비밀번호 변경에 실패했습니다.');
      setIsSubmitting(false);
      return;
    }
    setIsSuccess(true);
    setTimeout(() => navigate('/'), 1500);
  };

  if (isSuccess) {
    return (
      <main className="auth-page-wrapper">
        <div className="auth-content-box" style={{ textAlign: 'center' }}>
          <div
            style={{
              width: '48px',
              height: '48px',
              background: '#f0fdf4',
              color: '#18794e',
              borderRadius: '999px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              margin: '0 auto 20px',
              fontSize: '20px',
            }}
          >
            ✓
          </div>
          <h1 className="brand-text" style={{ fontSize: '20px' }}>
            Password updated
          </h1>
          <p className="auth-secondary-action">Redirecting you to the home page...</p>
        </div>
      </main>
    );
  }

  return (
    <main className="auth-page-wrapper">
      <div className="auth-content-box">
        <header className="auth-brand-center" onClick={() => navigate('/')}>
          <img className="brand-mark" src={brandMark} alt="" />
          <span className="brand-text">Roombook</span>
        </header>

        <form className="auth-form" onSubmit={handleChangePassword}>
          {mustChangePassword && (
            <p className="auth-secondary-action" style={{ textAlign: 'center' }}>
              임시 비밀번호로 로그인했습니다. 계속하려면 새 비밀번호로 변경해 주세요.
            </p>
          )}
          <div className="auth-input-group">
            <label className="auth-label">
              {mustChangePassword ? 'Temporary Password' : 'Current Password'}
            </label>
            <input
              className="auth-input"
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
              placeholder="••••••••"
              autoFocus
            />
          </div>
          <div className="auth-input-group">
            <label className="auth-label">New Password</label>
            <input
              className="auth-input"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
              placeholder="At least 4 characters"
            />
          </div>
          <div className="auth-input-group">
            <label className="auth-label">Confirm New Password</label>
            <input
              className="auth-input"
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
              placeholder="••••••••"
            />
          </div>

          {errorMessage && (
            <p className="linear-error-message" style={{ textAlign: 'center' }}>
              {errorMessage}
            </p>
          )}

          <button className="auth-submit-button" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Updating...' : 'Update Password'}
          </button>

          {!mustChangePassword && (
            <button
              className="nav-menu-item"
              type="button"
              onClick={() => navigate('/')}
              style={{ marginTop: '8px' }}
            >
              Cancel
            </button>
          )}
        </form>
      </div>
    </main>
  );
}

export default ChangePasswordPage;
