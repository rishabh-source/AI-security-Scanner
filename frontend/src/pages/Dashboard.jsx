import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { listResources } from '../api';
import StatusBadge from '../components/StatusBadge';
import LoadingSpinner from '../components/LoadingSpinner';
import { Bot, PlusCircle, AlertCircle } from 'lucide-react';

export default function Dashboard() {
  const [resources, setResources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    async function load() {
      try {
        const data = await listResources();
        setResources(data);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  if (loading) return <LoadingSpinner message="Loading your resources..." />;

  if (error) {
    return (
      <div style={{ padding: '2rem', background: 'rgba(239, 68, 68, 0.1)', color: 'var(--error)', borderRadius: 'var(--radius-md)' }}>
        <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}><AlertCircle /> Error loading resources</h3>
        <p style={{ marginTop: '0.5rem' }}>{error}</p>
      </div>
    );
  }

  if (resources.length === 0) {
    return (
      <div className="glass-card empty-state fade-in">
        <Bot size={48} style={{ margin: '0 auto 1rem', opacity: 0.5, color: 'var(--accent-cyan)' }} />
        <h2>No Bots Connected Yet</h2>
        <p style={{ margin: '1rem 0 2rem' }}>Connect your first Botpress bot to start running security scans.</p>
        <Link to="/onboard" className="btn btn-primary">
          <PlusCircle size={18} />
          Onboard New Bot
        </Link>
      </div>
    );
  }

  return (
    <div className="fade-in">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2rem' }}>
        <h2>Your Resources</h2>
        <Link to="/onboard" className="btn btn-primary">
          <PlusCircle size={18} />
          Add Bot
        </Link>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: '1.5rem' }}>
        {resources.map((res) => (
          <div 
            key={res.id} 
            className="glass-card" 
            style={{ padding: '1.5rem', cursor: 'pointer', display: 'flex', flexDirection: 'column', gap: '1rem' }}
            onClick={() => navigate(`/resources/${res.id}`)}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
              <div>
                <h3 style={{ fontSize: '1.125rem', marginBottom: '0.25rem' }}>{res.resource_name}</h3>
                <div style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>{res.account_name}</div>
              </div>
              <Bot style={{ color: 'var(--accent-violet)', opacity: 0.8 }} />
            </div>
            
            <div style={{ fontSize: '0.875rem', color: 'var(--text-muted)' }}>
              Webhook ID: {res.webhook_id.length > 8 ? res.webhook_id.substring(0, 8) + '...' : res.webhook_id}
            </div>

            <div style={{ marginTop: 'auto', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <StatusBadge status={res.validation_status} />
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                {new Date(res.created_at).toLocaleDateString()}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
