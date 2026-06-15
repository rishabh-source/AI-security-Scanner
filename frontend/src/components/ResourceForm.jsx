import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { createResource, validateResource, getConfig } from '../api';
import { CheckCircle, AlertCircle, Loader } from 'lucide-react';

export default function ResourceForm() {
  const navigate = useNavigate();
  const [formData, setFormData] = useState({
    account_name: '',
    resource_name: '',
    webhook_id: '',
    encryption_key: '',
    user_id: '',
    description: ''
  });
  
  const [validating, setValidating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [validationResult, setValidationResult] = useState(null);
  const [error, setError] = useState(null);

  // Pre-fill webhook ID from server config (env var)
  useEffect(() => {
    getConfig().then(config => {
      if (config.default_webhook_id) {
        setFormData(prev => ({ ...prev, webhook_id: config.default_webhook_id }));
      }
    }).catch(() => {}); // Ignore if config endpoint unavailable
  }, []);

  const handleChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
    setValidationResult(null); // Reset validation on change
  };

  const handleValidate = async (e) => {
    e.preventDefault();
    if (!formData.account_name || !formData.resource_name || !formData.webhook_id) {
      setError('Please fill out all required fields first');
      return;
    }
    
    setValidating(true);
    setError(null);
    try {
      // Create temp resource to validate
      const tempRes = await createResource(formData);
      const result = await validateResource(tempRes.id);
      setValidationResult(result);
      if (result.valid) {
        // If valid, auto-save and navigate
        navigate(`/resources/${tempRes.id}`);
      }
    } catch (err) {
      setError(err.message);
      setValidationResult({ valid: false, message: err.message });
    } finally {
      setValidating(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const res = await createResource(formData);
      navigate(`/resources/${res.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="glass-card fade-in" style={{ padding: '2rem', maxWidth: '600px', margin: '0 auto' }}>
      {formData.webhook_id && (
        <div style={{
          padding: '1rem',
          background: 'rgba(6, 182, 212, 0.1)',
          border: '1px solid rgba(6, 182, 212, 0.3)',
          borderRadius: 'var(--radius-sm)',
          marginBottom: '1.5rem',
          display: 'flex',
          gap: '0.5rem',
          alignItems: 'flex-start',
          flexDirection: 'column'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--accent-cyan)', fontWeight: 600, fontSize: '0.875rem' }}>
            <CheckCircle size={16} />
            Webhook ID Pre-Configured
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
            Bot Webhook ID: <code style={{ background: 'rgba(0,0,0,0.3)', padding: '0.15rem 0.4rem', borderRadius: '4px', color: 'var(--text-primary)', fontFamily: 'monospace' }}>{formData.webhook_id}</code>
          </div>
        </div>
      )}
      <form onSubmit={handleSave}>
        <div className="form-group">
          <label className="form-label">Account Name *</label>
          <input 
            type="text" 
            name="account_name" 
            value={formData.account_name} 
            onChange={handleChange}
            className="input-field"
            placeholder="e.g. Acme Corp"
            required
          />
        </div>
        
        <div className="form-group">
          <label className="form-label">Resource Name *</label>
          <input 
            type="text" 
            name="resource_name" 
            value={formData.resource_name} 
            onChange={handleChange}
            className="input-field"
            placeholder="e.g. Customer Support Bot"
            required
          />
        </div>
        
        <div className="form-group">
          <label className="form-label">Webhook ID *</label>
          <input 
            type="text" 
            name="webhook_id" 
            value={formData.webhook_id} 
            onChange={handleChange}
            className="input-field"
            placeholder="Find this in Botpress Chat Integration config"
            required
          />
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
            Base URL: https://chat.botpress.cloud/[WEBHOOK_ID]
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
          <div className="form-group">
            <label className="form-label">Encryption Key (Optional)</label>
            <input 
              type="password" 
              name="encryption_key" 
              value={formData.encryption_key} 
              onChange={handleChange}
              className="input-field"
              placeholder="Leave blank if disabled"
            />
          </div>
          
          <div className="form-group">
            <label className="form-label">User ID (Optional)</label>
            <input 
              type="text" 
              name="user_id" 
              value={formData.user_id} 
              onChange={handleChange}
              className="input-field"
              placeholder="Custom user identifier"
            />
          </div>
        </div>

        <div className="form-group">
          <label className="form-label">Description (Optional)</label>
          <textarea 
            name="description" 
            value={formData.description} 
            onChange={handleChange}
            className="input-field"
            placeholder="What does this bot do?"
          />
        </div>

        {error && (
          <div style={{ padding: '1rem', background: 'rgba(239, 68, 68, 0.1)', color: 'var(--error)', borderRadius: 'var(--radius-sm)', marginBottom: '1.5rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <AlertCircle size={18} />
            {error}
          </div>
        )}
        
        {validationResult && !error && (
          <div style={{ 
            padding: '1rem', 
            background: validationResult.valid ? 'rgba(16, 185, 129, 0.1)' : 'rgba(239, 68, 68, 0.1)', 
            color: validationResult.valid ? 'var(--success)' : 'var(--error)', 
            borderRadius: 'var(--radius-sm)', 
            marginBottom: '1.5rem',
            display: 'flex',
            gap: '0.5rem',
            alignItems: 'center'
          }}>
            {validationResult.valid ? <CheckCircle size={18} /> : <AlertCircle size={18} />}
            {validationResult.message}
          </div>
        )}

        <div style={{ display: 'flex', gap: '1rem', justifyContent: 'flex-end' }}>
          <button 
            type="button" 
            onClick={handleValidate} 
            className="btn btn-secondary"
            disabled={validating || saving}
          >
            {validating ? <Loader size={18} className="loading-spinner" style={{ border: 'none', borderTop: '2px solid currentColor' }}/> : 'Validate Connection'}
          </button>
          <button 
            type="submit" 
            className="btn btn-primary"
            disabled={saving || validating}
          >
            {saving ? 'Saving...' : 'Save Resource'}
          </button>
        </div>
      </form>
    </div>
  );
}
