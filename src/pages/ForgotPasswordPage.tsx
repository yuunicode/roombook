import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { requestPasswordReset } from '../api';
import brandMark from '../brand-mark.svg';

function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSubmitted, setIsSubmitted] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) {
      setErrorMessage('이메일을 입력하세요.');
      return;
    }
    setIsSubmitting(true);
    setErrorMessage('');
    try {
      await requestPasswordReset(email.trim().toLowerCase());
      setIsSubmitted(true);
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '요청에 실패했습니다.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="auth-page-wrapper">
      <div className="auth-content-box">
        <header className="auth-brand-center" onClick={() => navigate('/login')}>
          <img className="brand-mark" src={brandMark} alt="" />
          <span className="brand-text">Roombook</span>
        </header>

        {isSubmitted ? (
          <div className="auth-form" style={{ textAlign: 'center' }}>
            <p className="auth-secondary-action">
              등록된 계정이면 회사 메일로 임시 비밀번호를 보냈습니다.
              <br />
              임시 비밀번호로 로그인하면 새 비밀번호로 변경하게 됩니다.
              <br />몇 분이 지나도 메일이 오지 않으면 관리자에게 문의해 주세요.
            </p>
            <button className="auth-submit-button" type="button" onClick={() => navigate('/login')}>
              로그인으로 돌아가기
            </button>
          </div>
        ) : (
          <form className="auth-form" onSubmit={handleSubmit}>
            <p className="auth-secondary-action" style={{ textAlign: 'center' }}>
              계정 이메일을 입력하면 회사 메일로 임시 비밀번호를 보내드립니다.
            </p>
            <div className="auth-input-group">
              <label className="auth-label">Email</label>
              <input
                className="auth-input"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="name@company.com"
                autoFocus
              />
            </div>

            {errorMessage && (
              <p className="linear-error-message" style={{ textAlign: 'center' }}>
                {errorMessage}
              </p>
            )}

            <button className="auth-submit-button" type="submit" disabled={isSubmitting}>
              {isSubmitting ? '요청 중...' : '임시 비밀번호 받기'}
            </button>

            <button
              className="nav-menu-item"
              type="button"
              onClick={() => navigate('/login')}
              style={{ marginTop: '8px' }}
            >
              로그인으로 돌아가기
            </button>
          </form>
        )}
      </div>
    </main>
  );
}

export default ForgotPasswordPage;
