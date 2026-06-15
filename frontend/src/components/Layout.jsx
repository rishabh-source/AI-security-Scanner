import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Shield, LayoutDashboard, PlusCircle } from 'lucide-react';

export default function Layout({ children }) {
  const location = useLocation();

  return (
    <div>
      <nav style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        height: '4rem',
        background: 'rgba(10, 14, 23, 0.8)',
        backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--border-subtle)',
        zIndex: 50,
        display: 'flex',
        alignItems: 'center',
        padding: '0 2rem'
      }}>
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: '2rem' }}>
          <Link to="/" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', textDecoration: 'none' }}>
            <Shield style={{ color: 'var(--accent-cyan)' }} />
            <span style={{ fontSize: '1.25rem', fontWeight: 700 }} className="gradient-text">
              AI Security Scanner
            </span>
          </Link>
          
          <div style={{ display: 'flex', gap: '1rem' }}>
            <Link 
              to="/" 
              className="btn btn-secondary" 
              style={{ border: 'none', background: location.pathname === '/' ? 'rgba(255,255,255,0.05)' : 'transparent' }}
            >
              <LayoutDashboard size={18} />
              Dashboard
            </Link>
            <Link 
              to="/onboard" 
              className="btn btn-primary"
            >
              <PlusCircle size={18} />
              Onboard Bot
            </Link>
          </div>
        </div>
      </nav>

      <main className="app-container">
        {children}
      </main>
    </div>
  );
}
