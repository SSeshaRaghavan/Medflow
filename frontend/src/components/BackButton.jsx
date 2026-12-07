import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

export default function BackButton({ className = '', label = 'Back' }) {
  const navigate = useNavigate();
  const { user } = useAuth();

  const roleHomeMap = {
    patient: '/patient',
    doctor: '/doctor',
    admin: '/admin',
  };
  const fallbackPath = user ? (roleHomeMap[user.role] || '/') : '/';

  const handleBack = () => {
    if (window.history.state && window.history.state.idx > 0) {
      navigate(-1);
    } else {
      navigate(fallbackPath, { replace: true });
    }
  };

  return (
    <button
      type="button"
      onClick={handleBack}
      aria-label="Go back"
      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${className}`}
    >
      <ArrowLeft size={15} />
      <span>{label}</span>
    </button>
  );
}
