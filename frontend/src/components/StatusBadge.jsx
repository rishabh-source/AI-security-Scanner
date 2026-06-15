import React from 'react';

export default function StatusBadge({ status }) {
  let displayStatus = status;
  if (!status) displayStatus = 'pending';
  
  return (
    <span className={`status-badge ${displayStatus}`}>
      <span className="status-dot"></span>
      {displayStatus === 'pending' ? 'Not Validated' : displayStatus}
    </span>
  );
}
