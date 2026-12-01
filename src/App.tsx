import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import {
  TimetablePage,
  LoginPage,
  ChangePasswordPage,
  ForgotPasswordPage,
  AdminPage,
} from './pages';
import { useVersionRefresh } from './hooks';
import MainLayout from './layouts/MainLayout';
import { useAppState } from './stores';

function AuthLoadingScreen() {
  return (
    <main className="auth-page-wrapper">
      <div className="auth-content-box" style={{ textAlign: 'center' }}>
        <p className="auth-secondary-action">세션 확인 중...</p>
      </div>
    </main>
  );
}

function ProtectedRoute() {
  const { isAuthResolved, isLoggedIn, mustChangePassword } = useAppState();
  const location = useLocation();

  if (!isAuthResolved) {
    return <AuthLoadingScreen />;
  }
  if (!isLoggedIn) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (mustChangePassword && location.pathname !== '/change-password') {
    return <Navigate to="/change-password" replace />;
  }
  return <Outlet />;
}

function PublicOnlyRoute() {
  const { isAuthResolved, isLoggedIn } = useAppState();

  if (!isAuthResolved) {
    return <AuthLoadingScreen />;
  }
  if (isLoggedIn) {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

function App() {
  useVersionRefresh();

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<ProtectedRoute />}>
          <Route element={<MainLayout />}>
            <Route path="/" element={<TimetablePage />} />
            <Route path="/admin" element={<AdminPage />} />
          </Route>
          <Route path="/change-password" element={<ChangePasswordPage />} />
        </Route>
        <Route element={<PublicOnlyRoute />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
