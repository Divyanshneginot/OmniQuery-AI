import React, { useState, useRef } from 'react';
import {
  X,
  UploadCloud,
  FileSpreadsheet,
  Check,
  AlertCircle,
  RefreshCw,
  ArrowRight,
  Database,
  Globe,
  Files,
  Trash2,
  ShieldCheck
} from 'lucide-react';

interface UploadDatasetModalProps {
  isOpen: boolean;
  onClose: () => void;
  onUploadSuccess: (tableName: string) => void;
}

interface IngestedTableSummary {
  table_name: string;
  row_count: number;
  columns: string[];
}

export const UploadDatasetModal: React.FC<UploadDatasetModalProps> = ({
  isOpen,
  onClose,
  onUploadSuccess
}) => {
  const [activeTab, setActiveTab] = useState<'batch' | 'remote'>('batch');

  // Batch Upload State
  const [dragActive, setDragActive] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ingestedResults, setIngestedResults] = useState<IngestedTableSummary[] | null>(null);

  // Remote URL State
  const [remoteUrl, setRemoteUrl] = useState('');
  const [tableName, setTableName] = useState('');
  const [remoteLoading, setRemoteLoading] = useState(false);
  const [remoteError, setRemoteError] = useState<string | null>(null);
  const [remoteSuccess, setRemoteSuccess] = useState<IngestedTableSummary | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!isOpen) return null;

  const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '');

  // File size formatter helper
  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  // Derive sanitized table name from URL or filename
  const deriveTableName = (urlOrName: string): string => {
    try {
      const clean = urlOrName.split('?')[0].split('#')[0];
      const filename = clean.split('/').pop() || 'dataset';
      const base = filename.replace(/\.(csv|parquet|json|xlsx|xls|txt)$/i, '');
      return base.replace(/[^a-zA-Z0-9_]/g, '_').toLowerCase().slice(0, 40) || 'dataset';
    } catch {
      return 'dataset';
    }
  };

  // Drag & drop handlers
  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const newFiles = Array.from(e.dataTransfer.files);
      setFiles(prev => [...prev, ...newFiles].slice(0, 10));
      setError(null);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      const newFiles = Array.from(e.target.files);
      setFiles(prev => [...prev, ...newFiles].slice(0, 10));
      setError(null);
    }
  };

  const handleRemoveFile = (index: number) => {
    setFiles(prev => prev.filter((_, idx) => idx !== index));
  };

  // Batch upload execution
  const handleBatchUpload = async () => {
    if (files.length === 0) return;
    setUploading(true);
    setError(null);

    try {
      if (files.length === 1) {
        // Single file upload endpoint
        const formData = new FormData();
        formData.append('file', files[0]);

        const res = await fetch(`${apiBase}/dataset/upload`, {
          method: 'POST',
          body: formData
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => ({ detail: 'Upload failed' }));
          throw new Error(errData.detail || 'Upload failed');
        }

        const data = await res.json();
        const dataset = data.dataset;
        setIngestedResults([{
          table_name: dataset.table_name,
          row_count: dataset.row_count,
          columns: dataset.columns || []
        }]);
        onUploadSuccess(dataset.table_name);
      } else {
        // Multi-file batch upload endpoint
        const formData = new FormData();
        for (const file of files) {
          formData.append('files', file);
        }

        const res = await fetch(`${apiBase}/dataset/upload-batch`, {
          method: 'POST',
          body: formData
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => ({ detail: 'Batch upload failed' }));
          throw new Error(errData.detail || 'Batch upload failed');
        }

        const data = await res.json();
        const tables: IngestedTableSummary[] = data.ingested_tables || [];
        setIngestedResults(tables);
        if (tables.length > 0) {
          onUploadSuccess(tables[0].table_name);
        }
      }
    } catch (err: any) {
      setError(err.message || 'Failed to ingest batch datasets');
    } finally {
      setUploading(false);
    }
  };

  // Remote URL execution
  const handleRemoteIngest = async () => {
    if (!remoteUrl.trim()) return;
    setRemoteLoading(true);
    setRemoteError(null);

    const derived = tableName.trim() || deriveTableName(remoteUrl);

    try {
      const res = await fetch(`${apiBase}/dataset/remote`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: remoteUrl.trim(),
          table_name: derived
        })
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({ detail: 'Remote ingest failed' }));
        throw new Error(errData.detail || 'Failed to ingest remote dataset');
      }

      const data = await res.json();
      setRemoteSuccess({
        table_name: data.table_name || derived,
        row_count: data.row_count || 0,
        columns: data.columns || []
      });
      onUploadSuccess(data.table_name || derived);
    } catch (err: any) {
      setRemoteError(err.message || 'Remote URL ingestion failed');
    } finally {
      setRemoteLoading(false);
    }
  };

  const handleResetBatch = () => {
    setFiles([]);
    setIngestedResults(null);
    setError(null);
  };

  const handleResetRemote = () => {
    setRemoteUrl('');
    setTableName('');
    setRemoteSuccess(null);
    setRemoteError(null);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md animate-fadeIn text-xs">
      <div className="bg-[var(--panel)] border border-[var(--line)] w-full max-w-xl shadow-2xl text-[var(--ink)]">
        
        {/* Header */}
        <div className="bg-[var(--panel-card)] px-5 py-4 border-b border-[var(--line)] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 border border-[var(--line)] text-[var(--accent)] bg-[var(--panel-input)]">
              <Database className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-xs font-semibold text-[var(--ink-bright)] uppercase tracking-wider font-mono-tech">
                Ingest Dataset · BYOD
              </h3>
              <p className="text-[10px] text-[var(--muted)] font-mono-tech mt-0.5">
                Load local files or remote Parquet/CSV URLs directly into embedded DuckDB
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close upload modal"
            className="text-[var(--muted)] hover:text-[var(--ink-bright)] p-1.5 transition-colors border border-transparent hover:border-[var(--line)]"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Tab Switcher */}
        <div className="flex border-b border-[var(--line)] bg-[var(--panel-input)]">
          <button
            onClick={() => setActiveTab('batch')}
            className={`flex-1 py-2.5 px-4 font-mono-tech text-[10px] uppercase tracking-wider font-medium flex items-center justify-center gap-2 border-b-2 transition-all ${
              activeTab === 'batch'
                ? 'border-[var(--accent)] text-[var(--ink-bright)] bg-[var(--panel)]'
                : 'border-transparent text-[var(--muted)] hover:text-[var(--ink)]'
            }`}
          >
            <Files className="h-3.5 w-3.5" />
            <span>Batch File Upload</span>
            {files.length > 0 && (
              <span className="px-1.5 py-0.2 bg-[var(--accent)] text-[var(--paper)] text-[9px] font-bold">
                {files.length}
              </span>
            )}
          </button>

          <button
            onClick={() => setActiveTab('remote')}
            className={`flex-1 py-2.5 px-4 font-mono-tech text-[10px] uppercase tracking-wider font-medium flex items-center justify-center gap-2 border-b-2 transition-all ${
              activeTab === 'remote'
                ? 'border-[var(--accent)] text-[var(--ink-bright)] bg-[var(--panel)]'
                : 'border-transparent text-[var(--muted)] hover:text-[var(--ink)]'
            }`}
          >
            <Globe className="h-3.5 w-3.5" />
            <span>Remote URL / Parquet / S3</span>
          </button>
        </div>

        {/* Tab 1: Batch File Upload */}
        {activeTab === 'batch' && (
          <div className="p-5 space-y-4 max-h-[70vh] overflow-y-auto">
            {!ingestedResults ? (
              <>
                {/* Drag and Drop Zone */}
                <div
                  onDragEnter={handleDrag}
                  onDragLeave={handleDrag}
                  onDragOver={handleDrag}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  className={`border border-dashed p-6 text-center cursor-pointer transition-all flex flex-col items-center justify-center gap-2.5 ${
                    dragActive
                      ? 'border-[var(--accent)] bg-[var(--accent-muted)]'
                      : files.length > 0
                      ? 'border-[var(--line-strong)] bg-[var(--panel-card)]'
                      : 'border-[var(--line-strong)] bg-[var(--panel-card)] hover:border-[var(--accent)] hover:bg-[var(--panel-input)]'
                  }`}
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    accept=".csv,.parquet,.json,.xlsx,.xls,.txt"
                    onChange={handleFileChange}
                    className="hidden"
                  />

                  <div className="p-2.5 border border-[var(--line)] bg-[var(--panel-input)] text-[var(--accent)]">
                    <UploadCloud className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="font-mono-tech text-[11px] uppercase tracking-wider text-[var(--ink-bright)]">
                      Drop datasets here or click to browse
                    </p>
                    <p className="text-[10px] text-[var(--muted)] font-mono-tech mt-1">
                      Supports multiple .csv, .parquet, .json, .xlsx files (up to 10 files)
                    </p>
                  </div>
                </div>

                {/* Selected Files List */}
                {files.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center justify-between font-mono-tech text-[10px] uppercase tracking-wider text-[var(--muted)]">
                      <span>Selected Files ({files.length})</span>
                      <button
                        onClick={() => setFiles([])}
                        className="text-[var(--coral)] hover:underline flex items-center gap-1"
                      >
                        Clear All
                      </button>
                    </div>

                    <div className="max-h-40 overflow-y-auto border border-[var(--line)] divide-y divide-[var(--line)] bg-[var(--panel-card)]">
                      {files.map((f, idx) => (
                        <div key={idx} className="p-2 px-3 flex items-center justify-between text-[11px] font-mono-tech">
                          <div className="flex items-center gap-2 min-w-0">
                            <FileSpreadsheet className="h-3.5 w-3.5 text-[var(--accent)] flex-shrink-0" />
                            <span className="truncate text-[var(--ink-bright)]" title={f.name}>{f.name}</span>
                            <span className="text-[var(--muted)] text-[9px]">({formatFileSize(f.size)})</span>
                          </div>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleRemoveFile(idx);
                            }}
                            className="p-1 text-[var(--muted)] hover:text-[var(--coral)] transition-colors"
                            title="Remove file"
                            aria-label={`Remove ${f.name}`}
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {error && (
                  <div className="p-3 border border-[var(--coral)]/40 bg-[var(--coral-muted)] text-[var(--coral)] flex items-center gap-2 text-[10px] font-mono-tech">
                    <AlertCircle className="h-3.5 w-3.5 flex-shrink-0" />
                    <span>{error}</span>
                  </div>
                )}
              </>
            ) : (
              /* Batch Ingestion Success Preview */
              <div className="space-y-3 font-mono-tech">
                <div className="p-3 border border-[var(--success)]/40 bg-[var(--success)]/10 flex items-center gap-2 text-[var(--success)] font-semibold text-xs">
                  <Check className="h-4 w-4" />
                  <span>Successfully Ingested {ingestedResults.length} Table(s) into DuckDB!</span>
                </div>

                <div className="border border-[var(--line)] divide-y divide-[var(--line)] bg-[var(--panel-card)] max-h-48 overflow-y-auto">
                  {ingestedResults.map((item, idx) => (
                    <div key={idx} className="p-2.5 space-y-1">
                      <div className="flex items-center justify-between text-xs font-semibold text-[var(--ink-bright)]">
                        <span className="text-[var(--accent)]">{item.table_name}</span>
                        <span className="text-[10px] text-[var(--muted)]">{item.row_count.toLocaleString()} rows</span>
                      </div>
                      <p className="text-[9px] text-[var(--muted)] truncate">
                        Columns: {item.columns.join(', ')}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Tab 2: Remote URL / Parquet / S3 */}
        {activeTab === 'remote' && (
          <div className="p-5 space-y-4">
            {!remoteSuccess ? (
              <>
                <div className="space-y-1.5">
                  <label className="text-[var(--ink)] font-mono-tech text-[10px] uppercase tracking-wider flex items-center justify-between">
                    <span>Public Remote Dataset URL</span>
                    <span className="text-[var(--muted)] text-[9px]">HTTP / HTTPS</span>
                  </label>
                  <input
                    type="url"
                    placeholder="https://raw.githubusercontent.com/.../dataset.parquet"
                    value={remoteUrl}
                    onChange={(e) => {
                      setRemoteUrl(e.target.value);
                      if (!tableName) {
                        setTableName(deriveTableName(e.target.value));
                      }
                    }}
                    className="w-full bg-[var(--panel-input)] border border-[var(--line)] px-3 py-2 text-[var(--ink-bright)] placeholder-[var(--muted-dim)] focus:outline-none focus:border-[var(--accent)] font-mono-tech text-xs transition-colors"
                  />
                  <p className="text-[10px] text-[var(--muted)] font-mono-tech">
                    Direct public link to Parquet, CSV, or JSON dataset.
                  </p>
                </div>

                <div className="space-y-1.5">
                  <label className="text-[var(--ink)] font-mono-tech text-[10px] uppercase tracking-wider flex items-center justify-between">
                    <span>Target Table Name</span>
                    <span className="text-[var(--accent)] text-[9px]">Auto-derived</span>
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. remote_market_trends"
                    value={tableName}
                    onChange={(e) => setTableName(e.target.value.toLowerCase().replace(/[^a-z0-9_]/g, ''))}
                    className="w-full bg-[var(--panel-input)] border border-[var(--line)] px-3 py-2 text-[var(--ink-bright)] placeholder-[var(--muted-dim)] focus:outline-none focus:border-[var(--accent)] font-mono-tech text-xs transition-colors"
                  />
                </div>

                {/* SSRF Protection Notice */}
                <div className="p-3 border border-[var(--line)] bg-[var(--panel-card)] text-[10px] font-mono-tech text-[var(--muted)] flex items-start gap-2.5">
                  <ShieldCheck className="h-4 w-4 text-[var(--accent)] flex-shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    <p className="text-[var(--ink-bright)] font-semibold">SSRF Protection Active</p>
                    <p className="leading-relaxed">
                      Only public internet HTTP/HTTPS endpoints permitted. Private addresses (127.0.0.1, 10.x, 192.168.x) and cloud metadata services are blocked.
                    </p>
                  </div>
                </div>

                {remoteError && (
                  <div className="p-3 border border-[var(--coral)]/40 bg-[var(--coral-muted)] text-[var(--coral)] flex items-center gap-2 text-[10px] font-mono-tech">
                    <AlertCircle className="h-3.5 w-3.5 flex-shrink-0" />
                    <span>{remoteError}</span>
                  </div>
                )}
              </>
            ) : (
              /* Remote Ingestion Success Preview */
              <div className="space-y-3 font-mono-tech">
                <div className="p-3 border border-[var(--success)]/40 bg-[var(--success)]/10 flex items-center gap-2 text-[var(--success)] font-semibold text-xs">
                  <Check className="h-4 w-4" />
                  <span>Remote Dataset Ingested into DuckDB!</span>
                </div>

                <div className="p-3 border border-[var(--line)] bg-[var(--panel-card)] space-y-1.5 text-xs">
                  <p>• Table: <strong className="text-[var(--accent)]">{remoteSuccess.table_name}</strong></p>
                  <p>• Records: <strong>{remoteSuccess.row_count.toLocaleString()}</strong></p>
                  <p className="text-[10px] text-[var(--muted)]">
                    • Columns: {remoteSuccess.columns.join(', ')}
                  </p>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Footer Actions */}
        <div className="bg-[var(--panel-card)] px-5 py-3.5 border-t border-[var(--line)] flex items-center justify-between">
          <button
            onClick={onClose}
            className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--line-strong)] text-[var(--muted)] hover:text-[var(--ink)] text-[10px] font-mono-tech uppercase tracking-wider transition-colors"
          >
            Close
          </button>

          {activeTab === 'batch' ? (
            !ingestedResults ? (
              <button
                onClick={handleBatchUpload}
                disabled={files.length === 0 || uploading}
                className="flex items-center gap-1.5 px-4 py-1.5 bg-[var(--ink-bright)] text-[var(--paper)] hover:bg-[var(--accent)] font-mono-tech text-[10px] uppercase tracking-wider font-semibold transition-all disabled:opacity-30"
              >
                {uploading ? (
                  <>
                    <RefreshCw className="h-3 w-3 animate-spin" />
                    <span>Ingesting {files.length} File(s)...</span>
                  </>
                ) : (
                  <>
                    <span>Ingest All Files</span>
                    <ArrowRight className="h-3 w-3" />
                  </>
                )}
              </button>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  onClick={handleResetBatch}
                  className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--line-strong)] bg-[var(--panel-input)] text-[var(--muted)] hover:text-[var(--ink)] text-[10px] font-mono-tech uppercase tracking-wider"
                >
                  Upload More
                </button>
                <button
                  onClick={onClose}
                  className="px-4 py-1.5 bg-[var(--accent)] text-[var(--paper)] font-mono-tech text-[10px] uppercase tracking-wider font-semibold flex items-center gap-1.5"
                >
                  <span>Query Canvas ↘</span>
                </button>
              </div>
            )
          ) : (
            !remoteSuccess ? (
              <button
                onClick={handleRemoteIngest}
                disabled={!remoteUrl.trim() || remoteLoading}
                className="flex items-center gap-1.5 px-4 py-1.5 bg-[var(--ink-bright)] text-[var(--paper)] hover:bg-[var(--accent)] font-mono-tech text-[10px] uppercase tracking-wider font-semibold transition-all disabled:opacity-30"
              >
                {remoteLoading ? (
                  <>
                    <RefreshCw className="h-3 w-3 animate-spin" />
                    <span>Fetching & Ingesting...</span>
                  </>
                ) : (
                  <>
                    <span>Fetch & Ingest URL</span>
                    <ArrowRight className="h-3 w-3" />
                  </>
                )}
              </button>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  onClick={handleResetRemote}
                  className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--line-strong)] bg-[var(--panel-input)] text-[var(--muted)] hover:text-[var(--ink)] text-[10px] font-mono-tech uppercase tracking-wider"
                >
                  Ingest Another URL
                </button>
                <button
                  onClick={onClose}
                  className="px-4 py-1.5 bg-[var(--accent)] text-[var(--paper)] font-mono-tech text-[10px] uppercase tracking-wider font-semibold flex items-center gap-1.5"
                >
                  <span>Query Canvas ↘</span>
                </button>
              </div>
            )
          )}
        </div>
      </div>
    </div>
  );
};
