import React, { useState, useEffect } from 'react';
import { X, Sliders, Database, Check, Cpu, HardDrive, RefreshCw, AlertTriangle, RotateCcw, Info } from 'lucide-react';
import type { HealthResponse } from '../types';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSave: (selectedModel: string) => void;
  health: HealthResponse | null;
  selectedModel: string;
}

const STATUS_STYLE_MAP = {
  success: {
    container: 'border-[var(--success)]/40 bg-[var(--success)]/10 text-[var(--success)]',
    Icon: Check
  },
  info: {
    container: 'border-[var(--accent)]/40 bg-[var(--accent)]/10 text-[var(--accent)]',
    Icon: Info
  },
  error: {
    container: 'border-[var(--coral)]/40 bg-[var(--coral-muted)] text-[var(--coral)]',
    Icon: AlertTriangle
  }
} as const;

export const SettingsModal: React.FC<SettingsModalProps> = ({
  isOpen,
  onClose,
  onSave,
  health,
  selectedModel
}) => {
  const [modelName, setModelName] = useState<string>(
    selectedModel || health?.model || 'gemini-3.5-flash-lite'
  );
  const [storageMode, setStorageMode] = useState<'memory' | 'disk'>(
    health?.storage_mode ?? 'memory'
  );
  const [saved, setSaved] = useState(false);
  const [configLoading, setConfigLoading] = useState(false);
  const [resetLoading, setResetLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ text: string; type: 'success' | 'error' | 'info' } | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);

  useEffect(() => {
    if (isOpen) {
      setModelName(selectedModel || health?.model || 'gemini-3.5-flash-lite');
    }
  }, [isOpen, selectedModel, health?.model]);

  useEffect(() => {
    if (isOpen) {
      setStorageMode(health?.storage_mode ?? 'memory');
    }
  }, [isOpen, health?.storage_mode]);

  if (!isOpen) return null;

  const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '');
  const modelOptions =
    health?.allowed_models && health.allowed_models.length > 0
      ? health.allowed_models
      : [selectedModel || health?.model || 'gemini-3.5-flash-lite'];

  const handleSave = async () => {
    setConfigLoading(true);
    setStatusMsg(null);

    try {
      let hasWarning = false;
      if (storageMode !== (health?.storage_mode ?? 'memory')) {
        const res = await fetch(`${apiBase}/database/config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ storage_mode: storageMode })
        });

        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: 'Failed to update storage mode' }));
          throw new Error(err.detail || 'Failed to update database configuration');
        }

        const configRes = await res.json();
        if (configRes.warning) {
          hasWarning = true;
          setStatusMsg({ text: configRes.warning, type: 'info' });
        }
      }

      setSaved(true);
      setTimeout(() => {
        setSaved(false);
        onSave(modelName);
        onClose();
      }, hasWarning ? 1500 : 600);
    } catch (err: any) {
      setStatusMsg({ text: err.message || 'Config save failed', type: 'error' });
    } finally {
      setConfigLoading(false);
    }
  };

  const handleResetDatabase = async () => {
    if (!confirmReset) {
      setConfirmReset(true);
      return;
    }

    setResetLoading(true);
    setStatusMsg(null);
    try {
      const res = await fetch(`${apiBase}/database/reset`, {
        method: 'POST'
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Reset failed' }));
        throw new Error(err.detail || 'Failed to reset database');
      }
      setStatusMsg({ text: 'DuckDB engine reset! Custom tables purged and starter schemas restored.', type: 'success' });
      setConfirmReset(false);
      onSave(modelName);
    } catch (err: any) {
      setStatusMsg({ text: err.message || 'Reset failed', type: 'error' });
    } finally {
      setResetLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md animate-fadeIn text-xs">
      <div className="bg-[var(--panel)] border border-[var(--line)] w-full max-w-lg shadow-2xl text-[var(--ink)] max-h-[90vh] flex flex-col">
        
        {/* Header */}
        <div className="px-5 py-4 border-b border-[var(--line)] flex items-center justify-between bg-[var(--panel-card)] flex-shrink-0">
          <div className="flex items-center gap-3">
            <div className="p-2 border border-[var(--line)] text-[var(--accent)] bg-[var(--panel-input)]">
              <Sliders className="h-3.5 w-3.5" />
            </div>
            <div>
              <h3 className="text-xs font-semibold text-[var(--ink-bright)] uppercase tracking-wider font-mono-tech">
                OmniQuery Configuration
              </h3>
              <p className="text-[10px] text-[var(--muted)] font-mono-tech mt-0.5">
                Zero-Cost In-Memory OLAP & Google Gemini Intelligence
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close settings"
            className="text-[var(--muted)] hover:text-[var(--ink-bright)] p-1.5 transition-colors border border-transparent hover:border-[var(--line)]"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="p-5 space-y-5 overflow-y-auto flex-1">
          
          {/* Status Message */}
          {statusMsg && (() => {
            const { container, Icon } = STATUS_STYLE_MAP[statusMsg.type];
            return (
              <div className={`p-3 border font-mono-tech text-[10px] flex items-center gap-2 ${container}`}>
                <Icon className="h-3.5 w-3.5 flex-shrink-0" />
                <span>{statusMsg.text}</span>
              </div>
            );
          })()}

          {/* LLM Intelligence Status */}
          <div className="space-y-1.5">
            <div className="text-[var(--ink)] font-mono-tech text-[10px] uppercase tracking-wider flex items-center justify-between">
              <span>LLM Intelligence Status</span>
              <span className={`px-1.5 py-0.5 border text-[9px] uppercase tracking-wider ${
                health?.llm_configured
                  ? 'border-[var(--success)]/40 bg-[var(--success)]/10 text-[var(--success)]'
                  : 'border-[var(--accent)]/40 bg-[var(--accent)]/10 text-[var(--accent)]'
              }`}>
                {health?.llm_configured ? 'Configured (.env)' : 'Heuristic Fallback'}
              </span>
            </div>
            <div className="p-3 border border-[var(--line)] bg-[var(--panel-card)] font-mono-tech text-[10px] text-[var(--muted)] leading-relaxed">
              {health?.llm_configured
                ? 'Google Gemini API key is configured server-side via .env. Credentials are never stored in browser storage.'
                : 'No server-side GEMINI_API_KEY detected. Running in local Heuristic Fallback Mode. Configure GEMINI_API_KEY in backend .env to enable Gemini.'}
            </div>
          </div>

          {/* Gemini Model */}
          <div className="space-y-1.5">
            <label className="text-[var(--ink)] font-mono-tech text-[10px] uppercase tracking-wider flex items-center justify-between">
              <span>Model Selection</span>
            </label>
            <select
              value={modelName}
              onChange={(e) => setModelName(e.target.value)}
              className="w-full bg-[var(--panel-input)] border border-[var(--line)] px-3 py-2 text-[var(--ink-bright)] focus:outline-none focus:border-[var(--accent)] font-mono-tech text-xs transition-colors"
            >
              {modelOptions.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>

          {/* Analytical Engine Persistence Section */}
          <div className="border-t border-[var(--line)] pt-4 space-y-3">
            <div className="font-mono-tech text-[10px] uppercase tracking-wider text-[var(--ink-bright)] flex items-center gap-1.5 font-semibold">
              <Database className="h-3.5 w-3.5 text-[var(--accent)]" />
              <span>Analytical Engine Storage Mode</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {/* In-Memory Option */}
              <label
                className={`p-3 border cursor-pointer flex flex-col justify-between transition-all ${
                  storageMode === 'memory'
                    ? 'border-[var(--accent)] bg-[var(--accent)]/5 text-[var(--ink-bright)]'
                    : 'border-[var(--line)] bg-[var(--panel-card)] text-[var(--muted)] hover:border-[var(--line-strong)]'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <Cpu className={`h-4 w-4 ${storageMode === 'memory' ? 'text-[var(--accent)]' : 'text-[var(--muted)]'}`} />
                    <span className="font-mono-tech text-[11px] font-semibold">In-Memory (:memory:)</span>
                  </div>
                  <input
                    type="radio"
                    name="storageMode"
                    value="memory"
                    checked={storageMode === 'memory'}
                    onChange={() => setStorageMode('memory')}
                    className="accent-[var(--accent)]"
                  />
                </div>
                <p className="text-[10px] text-[var(--muted)] leading-relaxed font-mono-tech">
                  Ephemeral, maximum zero-latency speed. Cleared on process shutdown.
                </p>
              </label>

              {/* Persistent Disk Option */}
              <label
                className={`p-3 border cursor-pointer flex flex-col justify-between transition-all ${
                  storageMode === 'disk'
                    ? 'border-[var(--accent)] bg-[var(--accent)]/5 text-[var(--ink-bright)]'
                    : 'border-[var(--line)] bg-[var(--panel-card)] text-[var(--muted)] hover:border-[var(--line-strong)]'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <HardDrive className={`h-4 w-4 ${storageMode === 'disk' ? 'text-[var(--accent)]' : 'text-[var(--muted)]'}`} />
                    <span className="font-mono-tech text-[11px] font-semibold">Persistent Disk</span>
                  </div>
                  <input
                    type="radio"
                    name="storageMode"
                    value="disk"
                    checked={storageMode === 'disk'}
                    onChange={() => setStorageMode('disk')}
                    className="accent-[var(--accent)]"
                  />
                </div>
                <p className="text-[10px] text-[var(--muted)] leading-relaxed font-mono-tech">
                  Saved to local <code>omniquery.duckdb</code>. Custom tables and uploads survive restarts.
                </p>
              </label>
            </div>

            {/* Reset Database Button */}
            <div className="pt-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3 border border-[var(--line)] bg-[var(--panel-card)]">
              <div className="space-y-0.5">
                <span className="font-mono-tech text-[10px] font-semibold text-[var(--ink-bright)] uppercase tracking-wider block">
                  Reset Analytical Database
                </span>
                <span className="text-[10px] text-[var(--muted)] font-mono-tech block">
                  Flushes all uploaded BYOD datasets and reloads baseline starter schemas.
                </span>
              </div>

              <div className="flex items-center gap-2 flex-shrink-0">
                {confirmReset && (
                  <button
                    onClick={() => setConfirmReset(false)}
                    className="px-2.5 py-1 text-[10px] font-mono-tech uppercase text-[var(--muted)] hover:text-[var(--ink)]"
                  >
                    Cancel
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleResetDatabase}
                  disabled={resetLoading}
                  className={`px-3 py-1.5 border font-mono-tech text-[10px] uppercase tracking-wider flex items-center gap-1.5 transition-all ${
                    confirmReset
                      ? 'border-[var(--coral)] bg-[var(--coral)] text-white font-bold animate-pulse'
                      : 'border-[var(--coral)]/50 hover:border-[var(--coral)] text-[var(--coral)] bg-[var(--coral-muted)] hover:bg-[var(--coral)] hover:text-white'
                  }`}
                >
                  {resetLoading ? (
                    <>
                      <RefreshCw className="h-3 w-3 animate-spin" />
                      <span>Resetting...</span>
                    </>
                  ) : confirmReset ? (
                    <>
                      <AlertTriangle className="h-3 w-3" />
                      <span>Confirm Purge!</span>
                    </>
                  ) : (
                    <>
                      <RotateCcw className="h-3 w-3" />
                      <span>Reset Database</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-5 py-3.5 border-t border-[var(--line)] flex items-center justify-end gap-3 bg-[var(--panel-card)] flex-shrink-0">
          <button
            onClick={onClose}
            className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--line-strong)] text-[var(--muted)] hover:text-[var(--ink)] text-[10px] font-mono-tech uppercase tracking-wider transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            disabled={configLoading}
            className="flex items-center gap-1.5 px-4 py-1.5 bg-[var(--ink-bright)] text-[var(--paper)] hover:bg-[var(--accent)] text-[10px] font-mono-tech uppercase tracking-wider font-semibold transition-all disabled:opacity-50"
          >
            {configLoading ? (
              <>
                <RefreshCw className="h-3 w-3 animate-spin" />
                <span>Applying...</span>
              </>
            ) : saved ? (
              <>
                <Check className="h-3 w-3 text-emerald-600" />
                <span>Saved ✓</span>
              </>
            ) : (
              <span>Save & Apply ↘</span>
            )}
          </button>
        </div>
      </div>
    </div>
  );
};
