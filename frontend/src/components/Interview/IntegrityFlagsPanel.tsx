import React from 'react';
import { ShieldAlert, ShieldCheck } from 'lucide-react';
import { flagLabelFor } from '../../utils/integrity';

export interface IntegrityFlagEntry {
  type: string;
  detail: string;
  at: number;
  severity?: string;
}

interface Props {
  flags: IntegrityFlagEntry[];
}

const IntegrityFlagsPanel: React.FC<Props> = ({ flags }) => {
  const recent = flags.slice(-8).reverse();
  return (
    <div className="panel rounded-xl p-5 space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="label-eyebrow flex items-center gap-1.5">
          <ShieldAlert className="w-3.5 h-3.5" />
          Integrity flags
        </h4>
        <span
          className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-semibold tabular-nums"
          style={flags.length > 0
            ? { background: 'var(--warning-subtle)', border: '1px solid var(--warning-border)', color: 'var(--warning)' }
            : { background: 'var(--success-subtle)', border: '1px solid var(--success-border)', color: 'var(--success)' }}
        >
          {flags.length}
        </span>
      </div>

      {recent.length === 0 ? (
        <p className="text-xs flex items-center gap-1.5" style={{ color: 'var(--foreground-tertiary)' }}>
          <ShieldCheck className="w-3.5 h-3.5" style={{ color: 'var(--success)' }} />
          No integrity flags raised.
        </p>
      ) : (
        <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1 custom-scrollbar">
          {recent.map((f, i) => {
            const danger = f.severity === 'high';
            return (
              <div
                key={`${f.at}-${i}`}
                className="px-3 py-2 rounded-lg text-xs"
                style={{
                  background: danger ? 'var(--danger-subtle)' : 'var(--warning-subtle)',
                  border: `1px solid ${danger ? 'var(--danger-border)' : 'var(--warning-border)'}`,
                }}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold" style={{ color: danger ? 'var(--danger)' : 'var(--warning)' }}>
                    {flagLabelFor(f.type)}
                  </span>
                  <span className="text-[10px] tabular-nums shrink-0" style={{ color: 'var(--foreground-tertiary)' }}>
                    {new Date(f.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                  </span>
                </div>
                {f.detail && (
                  <p className="mt-1 leading-relaxed" style={{ color: 'var(--foreground-secondary)' }}>{f.detail}</p>
                )}
              </div>
            );
          })}
        </div>
      )}

      <p className="text-[10px]" style={{ color: 'var(--foreground-tertiary)' }}>
        Behavioural review signals — logged for the interview report. They do not count toward the warning limit.
      </p>
    </div>
  );
};

export default IntegrityFlagsPanel;
