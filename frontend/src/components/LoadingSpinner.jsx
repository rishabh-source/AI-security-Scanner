import React from 'react';

export default function LoadingSpinner({ message }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '1rem', padding: '2rem' }}>
      <div className="loading-spinner"></div>
      {message && <div style={{ color: 'var(--text-secondary)', fontSize: '0.875rem' }}>{message}</div>}
    </div>
  );
}
