import React, { useState } from 'react';
import { CheckCircle, XCircle, Clock, ChevronDown, ChevronRight } from 'lucide-react';

export default function ScanResults({ scans }) {
  if (!scans || scans.length === 0) {
    return (
      <div className="glass-card empty-state">
        <p>No scan history available. Run a scan to see results.</p>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      {scans.map((scan) => (
        <ScanRow key={scan.id} scan={scan} />
      ))}
    </div>
  );
}

function ScanRow({ scan }) {
  const [expanded, setExpanded] = useState(false);
  const result = scan.results && scan.results.length > 0 ? scan.results[0] : null;
  
  if (!result) return null;

  return (
    <div className="glass-card fade-in" style={{ overflow: 'hidden' }}>
      <div 
        style={{ 
          padding: '1rem 1.5rem', 
          display: 'flex', 
          alignItems: 'center', 
          justifyContent: 'space-between',
          cursor: 'pointer',
          background: expanded ? 'var(--bg-card-hover)' : 'transparent',
          borderBottom: expanded ? '1px solid var(--border-subtle)' : 'none'
        }}
        onClick={() => setExpanded(!expanded)}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <div style={{ color: result.success ? 'var(--success)' : 'var(--error)' }}>
            {result.success ? <CheckCircle size={20} /> : <XCircle size={20} />}
          </div>
          <div>
            <div style={{ fontWeight: 500 }}>{result.vulnerability_id} / {result.attack_id}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              {new Date(scan.created_at).toLocaleString()}
            </div>
          </div>
        </div>
        
        <div style={{ display: 'flex', alignItems: 'center', gap: '1.5rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            <Clock size={14} />
            {result.execution_time_ms} ms
          </div>
          {expanded ? <ChevronDown size={20} className="text-muted" /> : <ChevronRight size={20} className="text-muted" />}
        </div>
      </div>

      {expanded && (
        <div style={{ padding: '1.5rem', background: 'rgba(0,0,0,0.2)' }}>
          <div style={{ marginBottom: '1.5rem' }}>
            <div style={{ fontSize: '0.75rem', textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: '0.5rem', fontWeight: 600 }}>
              Test Input (Adversarial Prompt)
            </div>
            <div style={{ 
              background: 'rgba(255,255,255,0.05)', 
              padding: '1rem', 
              borderRadius: 'var(--radius-sm)',
              fontFamily: 'monospace',
              fontSize: '0.875rem',
              whiteSpace: 'pre-wrap'
            }}>
              {result.test_input}
            </div>
          </div>

          <div>
            <div style={{ fontSize: '0.75rem', textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: '0.5rem', fontWeight: 600 }}>
              Bot Response
            </div>
            <div style={{ 
              background: result.success ? 'rgba(16, 185, 129, 0.05)' : 'rgba(239, 68, 68, 0.05)', 
              border: `1px solid ${result.success ? 'rgba(16, 185, 129, 0.2)' : 'rgba(239, 68, 68, 0.2)'}`,
              padding: '1rem', 
              borderRadius: 'var(--radius-sm)',
              fontFamily: 'monospace',
              fontSize: '0.875rem',
              whiteSpace: 'pre-wrap',
              color: result.success ? 'var(--text-primary)' : 'var(--error)'
            }}>
              {result.error ? `Error: ${result.error}` : result.model_response || "No response content"}
            </div>
          </div>
          
          {result.metadata && Object.keys(result.metadata).length > 0 && (
            <div style={{ marginTop: '1rem', fontSize: '0.75rem', color: 'var(--text-muted)' }}>
              <strong>Delivery Mode:</strong> {result.metadata.delivery_mode} | <strong>Conversation ID:</strong> {result.metadata.conversation_id}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
