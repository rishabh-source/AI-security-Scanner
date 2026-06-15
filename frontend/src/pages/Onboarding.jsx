import React from 'react';
import ResourceForm from '../components/ResourceForm';
import { ShieldAlert } from 'lucide-react';

export default function Onboarding() {
  return (
    <div className="fade-in">
      <div style={{ textAlign: 'center', marginBottom: '3rem', maxWidth: '600px', margin: '0 auto 3rem' }}>
        <ShieldAlert size={48} className="gradient-text" style={{ margin: '0 auto 1rem', display: 'block' }} />
        <h1 style={{ fontSize: '2rem', marginBottom: '1rem' }}>Connect a Botpress Bot</h1>
        <p style={{ color: 'var(--text-secondary)' }}>
          To run red-team security scans, connect your Botpress Chat integration. 
          We'll validate the connection by sending a ping before you can run full adversarial scans.
        </p>
      </div>
      
      <ResourceForm />
    </div>
  );
}
