import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { getResource, validateResource, scanResource, getScanHistory, deleteResource } from '../api';
import StatusBadge from '../components/StatusBadge';
import LoadingSpinner from '../components/LoadingSpinner';
import ScanPanel from '../components/ScanPanel';
import ScanResults from '../components/ScanResults';
import { ArrowLeft, Bot, Trash2, RefreshCw } from 'lucide-react';

export default function ResourceDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  
  const [resource, setResource] = useState(null);
  const [scans, setScans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [validating, setValidating] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState(null);

  const loadData = async () => {
    try {
      const [resData, scansData] = await Promise.all([
        getResource(id),
        getScanHistory(id)
      ]);
      setResource(resData);
      setScans(scansData.scans);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [id]);

  const handleValidate = async () => {
    setValidating(true);
    try {
      await validateResource(id);
      await loadData();
    } catch (err) {
      setError(`Validation failed: ${err.message}`);
    } finally {
      setValidating(false);
    }
  };

  const handleRunScan = async (scanRequest) => {
    setScanning(true);
    try {
      await scanResource(id, scanRequest);
      await loadData(); // Reload history
    } catch (err) {
      setError(`Scan failed: ${err.message}`);
    } finally {
      setScanning(false);
    }
  };

  const handleDelete = async () => {
    if (window.confirm('Are you sure you want to delete this resource and all its scan history?')) {
      try {
        await deleteResource(id);
        navigate('/');
      } catch (err) {
        setError(`Delete failed: ${err.message}`);
      }
    }
  };

  if (loading) return <LoadingSpinner message="Loading resource details..." />;
  if (error && !resource) return <div className="glass-card" style={{ padding: '2rem', color: 'var(--error)' }}>{error}</div>;
  if (!resource) return <div className="glass-card empty-state">Resource not found</div>;

  return (
    <div className="fade-in">
      <Link to="/" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '2rem', color: 'var(--text-secondary)' }}>
        <ArrowLeft size={16} /> Back to Dashboard
      </Link>

      {error && (
        <div style={{ padding: '1rem', background: 'rgba(239, 68, 68, 0.1)', color: 'var(--error)', borderRadius: 'var(--radius-sm)', marginBottom: '2rem' }}>
          {error}
        </div>
      )}

      {/* Resource Info Card */}
      <div className="glass-card" style={{ padding: '2rem', marginBottom: '2rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
          <div style={{ display: 'flex', gap: '1.5rem', alignItems: 'center' }}>
            <div style={{ width: '64px', height: '64px', background: 'rgba(255,255,255,0.05)', borderRadius: 'var(--radius-md)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Bot size={32} className="gradient-text" />
            </div>
            <div>
              <h1 style={{ fontSize: '1.5rem', marginBottom: '0.25rem' }}>{resource.resource_name}</h1>
              <div style={{ color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '1rem' }}>
                <span>{resource.account_name}</span>
                <span>•</span>
                <span style={{ fontFamily: 'monospace', fontSize: '0.875rem' }}>{resource.webhook_id.length > 12 ? resource.webhook_id.substring(0, 12) + '...' : resource.webhook_id}</span>
              </div>
            </div>
          </div>
          
          <div style={{ display: 'flex', gap: '1rem', alignItems: 'center' }}>
            <StatusBadge status={resource.validation_status} />
            <button className="btn btn-secondary" onClick={handleValidate} disabled={validating || scanning}>
              <RefreshCw size={16} className={validating ? 'loading-spinner' : ''} style={validating ? { border: 'none', borderTop: '2px solid currentColor' } : {}} />
              {validating ? 'Validating...' : 'Re-validate'}
            </button>
            <button className="btn btn-danger" onClick={handleDelete} disabled={validating || scanning}>
              <Trash2 size={16} />
              Delete
            </button>
          </div>
        </div>
        
        {resource.description && (
          <div style={{ marginTop: '1.5rem', paddingTop: '1.5rem', borderTop: '1px solid var(--border-subtle)', color: 'var(--text-secondary)' }}>
            {resource.description}
          </div>
        )}
      </div>

      {resource.validation_status !== 'validated' ? (
        <div className="glass-card empty-state" style={{ padding: '3rem' }}>
          <h3>Validation Required</h3>
          <p style={{ color: 'var(--text-secondary)', marginTop: '0.5rem', marginBottom: '1.5rem' }}>
            You must validate the connection to this Botpress bot before running scans.
          </p>
          <button className="btn btn-primary" onClick={handleValidate} disabled={validating}>
            {validating ? 'Validating...' : 'Validate Connection Now'}
          </button>
        </div>
      ) : (
        <>
          {/* Scan Panel */}
          <ScanPanel onRunScan={handleRunScan} isScanning={scanning} />

          {/* Scan History */}
          <h3 style={{ marginBottom: '1rem', marginTop: '3rem' }}>Scan History</h3>
          <ScanResults scans={scans} />
        </>
      )}
    </div>
  );
}
