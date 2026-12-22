import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { 
  AlertCircle, 
  BarChart2, 
  Activity, 
  BrainCircuit, 
  Upload, 
  CornerDownLeft, 
  RotateCcw,
  Square 
} from 'lucide-react';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { AgentTraceLog } from './components/AgentTraceLog';
import { ResultsWorkbench } from './components/ResultsWorkbench';
import { DashboardGrid } from './components/DashboardGrid';
import { ErrorBoundary } from './components/ErrorBoundary';
import { SettingsModal } from './components/SettingsModal';
import { KeyboardShortcutsModal } from './components/KeyboardShortcutsModal';
import { UploadDatasetModal } from './components/UploadDatasetModal';
import { ToastContainer } from './components/Toast';
import type { ToastMessage } from './components/Toast';
import type { 
  AgentStep, 
  QueryResultPayload, 
  HealthResponse, 
  SchemaResponse, 
  ThemeMode,
  PinnedDashboardCard,
  ActiveView
} from './types';
import { downloadCsv } from './utils';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '');

function sanitizeErrorMessage(msg: string): { friendly: string; technical?: string } {
  if (!msg) return { friendly: 'An unexpected issue occurred while analyzing data. Please try again.' };

  if (msg.includes('Failed to fetch') || msg.includes('NetworkError') || msg.includes('Server connection error')) {
    return {
      friendly: 'Unable to reach analytical backend. Ensure the backend server is running on http://localhost:8000.',
    };
  }

  return { friendly: msg };
}

const TEMPLATE_PROMPTS: Record<string, Array<{ title: string; description: string; query: string; icon: any; metric: string }>> = {
  saas: [
    {
      title: 'MRR Growth & Tier Analysis',
      description: 'Distribution of recurring revenue, customer counts, and average MRR by plan tier.',
      query: 'What is our total MRR and customer breakdown across plan tiers?',
      icon: BarChart2,
      metric: '2,500 accounts'
    },
    {
      title: 'Customer Churn Geography',
      description: 'Countries with the highest churned subscribers and churn date timeline.',
      query: 'Which countries have the highest number of churned customers?',
      icon: Activity,
      metric: '2,500 accounts'
    },
    {
      title: 'Engagement & Session Durations',
      description: 'Average customer engagement time across login, export, and query run events.',
      query: 'Show me total activity count and average session duration by event type.',
      icon: BrainCircuit,
      metric: '2,500 events'
    }
  ],
  ecommerce: [
    {
      title: 'Revenue & Margin by Category',
      description: 'Net sales revenue, order volumes, and profit margins across product categories.',
      query: 'Which product categories generate the highest net revenue and profit margins?',
      icon: BarChart2,
      metric: '2,500 orders'
    },
    {
      title: 'Delivery Fulfillment Status',
      description: 'Order fulfillment breakdown across delivered, shipped, processing, and returned.',
      query: 'Show me order counts and total revenue grouped by delivery status.',
      icon: Activity,
      metric: '2,500 orders'
    },
    {
      title: 'Top Inventory Stock Value',
      description: 'Product categories with highest inventory counts and average retail prices.',
      query: 'Which categories have the highest total stock value and inventory count?',
      icon: BrainCircuit,
      metric: '500 products'
    }
  ],
  telemetry: [
    {
      title: 'API Latency & p95 Percentiles',
      description: '95th percentile latency and average response times across all HTTP endpoints.',
      query: 'Show me average latency and p95 latency by endpoint ordered by slowest.',
      icon: Activity,
      metric: '3,000 logs'
    },
    {
      title: 'HTTP Error Rate Spikes',
      description: '4xx client errors and 5xx internal server error rates per service endpoint.',
      query: 'Which endpoints have the highest 4xx and 5xx error counts?',
      icon: BarChart2,
      metric: '3,000 requests'
    },
    {
      title: 'Traffic Volume by Method',
      description: 'Total request volume breakdown by HTTP method (GET, POST) and user-agent client.',
      query: 'Break down total API request volume by HTTP method and endpoint.',
      icon: BrainCircuit,
      metric: '3,000 logs'
    }
  ]
};

export const App: React.FC = () => {
  const [query, setQuery] = useState('');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [schema, setSchema] = useState<SchemaResponse | null>(null);
  const [activeTemplate, setActiveTemplate] = useState<string>('saas');
  const [steps, setSteps] = useState<AgentStep[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [queryResult, setQueryResult] = useState<QueryResultPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string>(() => `session_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`);
  const [queryHistory, setQueryHistory] = useState<string[]>([
    'What is our total MRR and customer breakdown across plan tiers?',
    'Which countries have the highest number of churned customers?',
    'Show me total activity count and average session duration by event type.'
  ]);

  // Executive Dashboard & Canvas Pinning State
  const [activeView, setActiveView] = useState<ActiveView>('workbench');
  const [pinnedCards, setPinnedCards] = useState<PinnedDashboardCard[]>(() => {
    try {
      const saved = localStorage.getItem('omniquery_pinned_cards_v1');
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  const MAX_PINNED_CARDS = 20;

  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const showToast = useCallback((message: string, type: 'success' | 'error' | 'info' = 'success') => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts(prev => [...prev, { id, message, type }]);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem('omniquery_pinned_cards_v1', JSON.stringify(pinnedCards));
    } catch (e: any) {
      console.warn('Failed to persist pinned cards to localStorage:', e);
      if (e?.name === 'QuotaExceededError' || e?.code === 22) {
        showToast('Storage quota exceeded. Older pinned cards or raw rows may need clearing.', 'error');
      }
    }
  }, [pinnedCards, showToast]);

  // Theme & Sidebar State
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = localStorage.getItem('theme');
    if (saved === 'light' || saved === 'dark') return saved;
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  });
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);

  // Modals & Notifications
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isShortcutsOpen, setIsShortcutsOpen] = useState(false);
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [selectedModel, setSelectedModel] = useState<string>(() => localStorage.getItem('geminiModel') || '');

  const inputRef = useRef<HTMLInputElement>(null);
  const mainRef = useRef<HTMLElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
      root.classList.remove('light');
    } else {
      root.classList.add('light');
      root.classList.remove('dark');
    }
    localStorage.setItem('theme', theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme(prev => (prev === 'dark' ? 'light' : 'dark'));
  };

  const fetchHealthAndSchema = useCallback(async () => {
    try {
      const [healthRes, schemaRes] = await Promise.all([
        fetch(`${API_BASE_URL}/health`),
        fetch(`${API_BASE_URL}/schema`)
      ]);
      if (healthRes.ok) {
        const hData: HealthResponse = await healthRes.json();
        setHealth(hData);
        if (hData.active_template) {
          setActiveTemplate(hData.active_template);
        }
        if (hData.model) {
          setSelectedModel(prev => {
            if (!prev) return hData.model;
            if (hData.allowed_models && hData.allowed_models.length > 0 && !hData.allowed_models.includes(prev)) {
              return hData.model;
            }
            return prev;
          });
        }
      }
      if (schemaRes.ok) {
        const sData: SchemaResponse = await schemaRes.json();
        setSchema(sData);
        if (sData.active_template) {
          setActiveTemplate(sData.active_template);
        }
      }
    } catch {
      console.warn('Backend offline or connecting...');
    }
  }, []);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      if (!active || document.hidden) return;
      await fetchHealthAndSchema();
    };
    void poll();
    const timer = setInterval(() => {
      void poll();
    }, 15000);

    const onVisibilityChange = () => {
      if (!document.hidden && active) {
        void fetchHealthAndSchema();
      }
    };
    document.addEventListener('visibilitychange', onVisibilityChange);

    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [fetchHealthAndSchema]);

  const handleSwitchTemplate = async (templateName: string) => {
    try {
      const res = await fetch(`${API_BASE_URL}/template/switch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ template: templateName })
      });
      if (!res.ok) throw new Error(`HTTP error ${res.status}`);
      const data = await res.json();
      setSchema(data.schema);
      setActiveTemplate(data.active_template);
      setHealth(prev => prev ? { ...prev, active_template: data.active_template } : null);
      showToast(`Activated ${templateName.toUpperCase()} starter template!`, 'success');
    } catch (err: any) {
      showToast(`Failed to switch template: ${err.message}`, 'error');
    }
  };

  const handleRunQuery = async (targetQuery?: string) => {
    const q = (targetQuery || query).trim();
    if (!q || isStreaming) return;

    setActiveView('workbench');
    setError(null);
    setSteps([]);
    setQueryResult(null);
    setIsStreaming(true);
    mainRef.current?.scrollTo({ top: 0, behavior: 'smooth' });

    if (!queryHistory.includes(q)) {
      setQueryHistory(prev => [q, ...prev.slice(0, 8)]);
    }

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await fetch(`${API_BASE_URL}/query/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: q,
          session_id: sessionId,
          ...(selectedModel ? { model: selectedModel } : {}),
        }),
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: Failed to stream query`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('Failed to open event stream reader');

      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      const processLine = (line: string) => {
        const trimmed = line.trim();
        if (trimmed.startsWith('data: ')) {
          try {
            const eventData = JSON.parse(trimmed.slice(6));
            if (eventData.type === 'step') {
              setSteps((prev) => {
                const existingIdx = prev.findIndex((s) => s.step === eventData.step);
                if (existingIdx >= 0) {
                  const copy = [...prev];
                  copy[existingIdx] = eventData;
                  return copy;
                }
                return [...prev, eventData];
              });
            } else if (eventData.type === 'complete' || eventData.type === 'result') {
              const payload = eventData.payload ?? eventData.data ?? eventData;
              setQueryResult(payload);
              mainRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
            } else if (eventData.type === 'error') {
              setError(eventData.message || 'Analysis error occurred.');
            }
          } catch (e) {
            console.error('Failed to parse SSE event JSON:', trimmed, e);
          }
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          processLine(line);
        }
      }

      if (buffer.trim()) {
        processLine(buffer);
      }
    } catch (err: any) {
      if (err?.name === 'AbortError') {
        showToast('Query stream stopped.', 'info');
      } else {
        console.error('Query execution error:', err);
        setError(err.message || 'Network error communicating with the agent.');
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setIsStreaming(false);
    }
  };

  const handleSelectQuery = (selectedQuery: string) => {
    setActiveView('workbench');
    setQuery(selectedQuery);
    handleRunQuery(selectedQuery);
  };

  const handleStopStream = () => {
    abortRef.current?.abort();
  };

  const handleNewAnalysis = useCallback(() => {
    abortRef.current?.abort();
    setActiveView('workbench');
    setQuery('');
    setQueryResult(null);
    setSteps([]);
    setError(null);
    setSessionId(`session_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`);
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping = !!target && (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable
      );

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setActiveView('workbench');
        inputRef.current?.focus();
        return;
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'n') {
        e.preventDefault();
        handleNewAnalysis();
        return;
      }
      if (e.key === 'Escape') {
        if (isSettingsOpen) setIsSettingsOpen(false);
        else if (isShortcutsOpen) setIsShortcutsOpen(false);
        else if (isUploadOpen) setIsUploadOpen(false);
        return;
      }
      if (e.key === '?' && !isTyping && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        setIsShortcutsOpen(prev => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [handleNewAnalysis, isSettingsOpen, isShortcutsOpen, isUploadOpen]);

  // Canvas Pinning & Drilldown Operations
  const handlePinCard = useCallback((payload: QueryResultPayload) => {
    setPinnedCards(prev => {
      const cardTitle = payload.chart_spec.title || payload.user_query || 'Analytical Synthesis';
      const existingIdx = prev.findIndex(c => 
        c.user_query === payload.user_query || c.title === cardTitle
      );

      const newCard: PinnedDashboardCard = {
        id: `pin_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
        title: cardTitle,
        user_query: payload.user_query,
        chart_type: payload.chart_spec.chart_type || 'bar',
        chart_spec: payload.chart_spec,
        rows: (payload.rows || []).slice(0, 50),
        columns: payload.columns,
        pinnedAt: new Date().toISOString(),
        execution_time_ms: payload.execution_time_ms,
        template: activeTemplate
      };

      if (existingIdx >= 0) {
        const updated = [...prev];
        updated[existingIdx] = newCard;
        showToast('Updated card on Executive Canvas!', 'info');
        return updated;
      }

      showToast('Pinned to Executive Dashboard!', 'success');
      return [newCard, ...prev].slice(0, MAX_PINNED_CARDS);
    });
  }, [showToast, activeTemplate]);

  const handleRemovePinnedCard = useCallback((id: string) => {
    setPinnedCards(prev => prev.filter(c => c.id !== id));
    showToast('Card removed from Canvas.', 'info');
  }, [showToast]);

  const handleClearPinnedCards = useCallback(() => {
    setPinnedCards([]);
    showToast('Canvas cleared.', 'info');
  }, [showToast]);

  const handleDrilldown = (drillQuery: string) => {
    setActiveView('workbench');
    setQuery(drillQuery);
    handleRunQuery(drillQuery);
  };

  const isCurrentResultPinned = useMemo(() => {
    if (!queryResult) return false;
    const title = queryResult.chart_spec.title || queryResult.user_query;
    return pinnedCards.some(c => c.user_query === queryResult.user_query || c.title === title);
  }, [queryResult, pinnedCards]);

  const handleExportData = () => {
    if (!queryResult || !queryResult.rows.length) {
      showToast('No tabular query data available to export.', 'error');
      return;
    }
    const filename = `omniquery_export_${Date.now()}`;
    downloadCsv(queryResult.columns, queryResult.rows, filename);
    showToast(`Exported ${queryResult.rows.length} rows to ${filename}.csv`, 'success');
  };

  const handleShare = () => {
    navigator.clipboard.writeText(window.location.href);
    showToast('Report URL copied to clipboard!', 'success');
  };

  const activePrompts = TEMPLATE_PROMPTS[activeTemplate.toLowerCase()] || TEMPLATE_PROMPTS.saas;

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[var(--paper)] text-[var(--ink)] antialiased font-sans">
      
      {/* Toast Notification Deck */}
      <ToastContainer toasts={toasts} onDismiss={dismissToast} />

      {/* Navigation & Catalog Sidebar */}
      <Sidebar
        schema={schema}
        health={health}
        activeTemplate={activeTemplate}
        onSelectTemplate={handleSwitchTemplate}
        onSelectQuery={handleSelectQuery}
        onNewAnalysis={handleNewAnalysis}
        onOpenUpload={() => setIsUploadOpen(true)}
        history={queryHistory}
        activeQuery={query}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={() => setIsSidebarCollapsed(prev => !prev)}
      />

      {/* Main Analytical Stage */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden relative">
        
        {/* Top Instrumentation Bar */}
        <TopBar
          health={health}
          activeTemplate={activeTemplate}
          onSelectTemplate={handleSwitchTemplate}
          activeTitle="OmniQuery AI · Autonomous BI"
          theme={theme}
          onToggleTheme={toggleTheme}
          onOpenSettings={() => setIsSettingsOpen(true)}
          onOpenShortcuts={() => setIsShortcutsOpen(true)}
          selectedModel={selectedModel}
          isSidebarCollapsed={isSidebarCollapsed}
          onToggleSidebar={() => setIsSidebarCollapsed(prev => !prev)}
          onShare={handleShare}
          onExport={queryResult ? handleExportData : undefined}
          lastLatency={queryResult?.execution_time_ms}
          activeView={activeView}
          onSelectView={setActiveView}
          pinnedCount={pinnedCards.length}
        />

        {/* Scrollable Canvas Area */}
        <main ref={mainRef} className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 flex justify-center telemetry-grid">
          <div className="w-full max-w-4xl xl:max-w-5xl space-y-6">

            {activeView === 'dashboard' ? (
              <ErrorBoundary fallbackTitle="Executive Dashboard Canvas Error">
                <DashboardGrid
                  cards={pinnedCards}
                  onRemoveCard={handleRemovePinnedCard}
                  onClearAll={handleClearPinnedCards}
                  onDrilldown={handleDrilldown}
                  onSwitchToWorkbench={() => {
                    setActiveView('workbench');
                    inputRef.current?.focus();
                  }}
                  activeTemplate={activeTemplate}
                />
              </ErrorBoundary>
            ) : (
              <>
                {/* User Inquiry Decision Guide / Header */}
            {(queryResult || isStreaming) && (
              <div className="border border-[var(--line-strong)] bg-[var(--panel-card)] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 animate-fadeIn">
                <div className="space-y-1 max-w-3xl">
                  <div className="flex items-center gap-2 font-mono-tech text-[10px] tracking-[0.14em] uppercase text-[var(--accent)]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
                    <span>Active Inquiry</span>
                  </div>
                  <div className="text-base sm:text-lg text-[var(--ink-bright)] font-normal tracking-[-0.02em] leading-snug">
                    {query || queryResult?.user_query}
                  </div>
                </div>

                <div className="font-mono-tech text-[9px] tracking-wider uppercase text-[var(--muted)] flex items-center gap-2 border-t sm:border-t-0 sm:border-l border-[var(--line)] pt-2 sm:pt-0 sm:pl-4 self-start sm:self-auto">
                  <span className={isStreaming ? "text-[var(--accent)] font-semibold" : "text-[var(--muted-dim)]"}>1 Introspect</span>
                  <span className="text-[var(--line-strong)]">/</span>
                  <span className={isStreaming ? "text-[var(--accent)] font-semibold" : "text-[var(--muted-dim)]"}>2 Plan SQL</span>
                  <span className="text-[var(--line-strong)]">/</span>
                  <span className={!isStreaming && queryResult ? "text-[var(--accent)] font-bold" : "text-[var(--muted-dim)]"}>3 Verify DuckDB</span>
                </div>
              </div>
            )}

            {/* Executive Analysis Notice Card */}
            {error && (() => {
              const { friendly } = sanitizeErrorMessage(error);
              return (
                <div className="p-4 sm:p-5 border border-[var(--coral)]/40 bg-[var(--panel-card)] space-y-3.5 animate-fadeIn">
                  <div className="flex items-start gap-3">
                    <div className="p-1.5 border border-[var(--coral)] text-[var(--coral)] flex-shrink-0">
                      <AlertCircle className="h-3.5 w-3.5" />
                    </div>
                    <div className="flex-1 space-y-1">
                      <h4 className="text-[10px] font-mono-tech uppercase tracking-wider text-[var(--coral)]">
                        Analysis Notice
                      </h4>
                      <p className="text-xs text-[var(--ink)] leading-relaxed">
                        {friendly}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[var(--line)]">
                    <button
                      type="button"
                      onClick={() => handleRunQuery()}
                      className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel-input)] text-[var(--ink)] hover:text-[var(--accent)] text-[10px] font-mono-tech uppercase tracking-wider transition-all flex items-center gap-1.5"
                    >
                      <RotateCcw className="h-3 w-3" />
                      <span>Retry Analysis</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleSelectQuery(activePrompts[0].query)}
                      className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel-card)] text-[var(--muted)] hover:text-[var(--ink)] text-[10px] font-mono-tech uppercase tracking-wider transition-colors"
                    >
                      Try Primary Prompt
                    </button>
                  </div>
                </div>
              );
            })()}

            {/* Execution Trace Stream */}
            <AgentTraceLog steps={steps} isStreaming={isStreaming} />

            {/* Query Results & Executive Memo */}
            {queryResult && (
              <ErrorBoundary fallbackTitle="Results Workbench Visualization Error">
                <ResultsWorkbench
                  payload={queryResult}
                  onSelectFollowup={handleSelectQuery}
                  onDrilldown={handleSelectQuery}
                  isLoading={isStreaming}
                  onShowToast={showToast}
                  onPinCard={handlePinCard}
                  isPinned={isCurrentResultPinned}
                />
              </ErrorBoundary>
            )}

            {/* Empty State / Editorial Hero */}
            {!queryResult && steps.length === 0 && !isStreaming && (
              <div className="py-6 sm:py-12 space-y-10 animate-fadeIn">
                
                {/* Hero Section */}
                <div className="space-y-4 max-w-3xl">
                  <div className="flex items-center gap-2.5 font-mono-tech text-[10px] tracking-[0.14em] uppercase text-[var(--accent)]">
                    <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)] animate-signal" />
                    <span>AUTONOMOUS BI · EMBEDDED DUCKDB OLAP · ZERO-COST</span>
                  </div>
                  
                  <h1 className="text-3xl sm:text-5xl lg:text-6xl font-light tracking-[-0.05em] text-[var(--ink-bright)] leading-[0.96]">
                    Autonomous intelligence<br className="hidden sm:inline" /> over any tabular data.
                  </h1>
                  
                  <p className="text-xs sm:text-sm text-[var(--muted)] max-w-xl font-normal leading-relaxed pt-1">
                    Instant natural language SQL synthesis, auto-charting, and self-healing analysis across SaaS subscriptions, E-Commerce transactions, and API telemetry. Powered by embedded DuckDB with zero cloud bills.
                  </p>
                </div>

                {/* Section Head */}
                <div className="space-y-4">
                  <div className="flex items-center justify-between border-b border-[var(--line)] pb-2.5">
                    <span className="font-mono-tech text-[10px] tracking-wider uppercase text-[var(--muted)] font-medium">
                      Starter Benchmarks ({activeTemplate.toUpperCase()})
                    </span>
                    <span className="font-mono-tech text-[9px] tracking-widest uppercase text-[var(--accent)]">
                      Ready to Run
                    </span>
                  </div>

                  {/* 3 Curated Prompt Cards */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    {activePrompts.map((item, idx) => {
                      const IconComponent = item.icon;
                      return (
                        <button
                          key={idx}
                          onClick={() => handleSelectQuery(item.query)}
                          className="text-left p-5 border border-[var(--line)] hover:border-[var(--line-strong)] bg-[var(--panel-card)] hover:-translate-y-0.5 transition-all flex flex-col justify-between group relative"
                        >
                          <div>
                            <div className="flex items-center justify-between mb-4">
                              <span className="p-1.5 border border-[var(--line)] bg-[var(--panel)] text-[var(--accent)]">
                                <IconComponent className="h-3.5 w-3.5" />
                              </span>
                              <span className="font-mono-tech text-[9px] uppercase tracking-wider text-[var(--muted)] border border-[var(--line)] px-1.5 py-0.5">
                                {item.metric}
                              </span>
                            </div>
                            <h3 className="text-xs sm:text-sm font-medium text-[var(--ink-bright)] group-hover:text-[var(--accent)] transition-colors">
                              {item.title}
                            </h3>
                            <p className="text-[11px] text-[var(--muted)] mt-1.5 leading-relaxed">
                              {item.description}
                            </p>
                          </div>

                          <div className="mt-5 pt-3 border-t border-[var(--line)] flex items-center justify-between font-mono-tech text-[9px] uppercase tracking-wider text-[var(--muted)] group-hover:text-[var(--accent)] transition-colors">
                            <span>Execute</span>
                            <span>START ↘</span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>

              </div>
            )}

              </>
            )}

          </div>
        </main>

        {/* Bottom Input Dock */}
        <footer className="p-4 sm:p-5 border-t border-[var(--line)] bg-[var(--paper)]/95 backdrop-blur-xl flex-shrink-0 flex justify-center">
          <div className="w-full max-w-4xl xl:max-w-5xl">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleRunQuery();
              }}
              className="border border-[var(--line-strong)] neon-focus bg-[var(--panel-input)] transition-all p-1.5 sm:p-2 flex items-center gap-2"
            >
              <button
                type="button"
                onClick={() => setIsUploadOpen(true)}
                title="Upload custom dataset (CSV, Parquet, JSON, Excel)"
                aria-label="Upload custom dataset"
                className="p-2 text-[var(--muted)] hover:text-[var(--accent)] hover:bg-[var(--panel-card)] border border-transparent hover:border-[var(--line)] transition-colors"
              >
                <Upload className="h-3.5 w-3.5" />
              </button>

              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask anything about MRR, orders, API latency, or uploaded data..."
                disabled={isStreaming}
                className="flex-1 text-xs sm:text-sm text-[var(--ink)] placeholder-[var(--muted-dim)] bg-transparent focus:outline-none px-2"
              />

              <kbd className="hidden sm:inline-flex items-center px-1.5 py-0.5 text-[9px] font-mono-tech text-[var(--muted-dim)] border border-[var(--line)] bg-[var(--paper)] flex-shrink-0">
                ⌘K
              </kbd>

              {isStreaming ? (
                <button
                  type="button"
                  onClick={handleStopStream}
                  className="px-2.5 py-2 border border-[var(--coral)]/50 bg-[var(--coral-muted)] text-[var(--coral)] hover:bg-[var(--coral)] hover:text-white transition-all flex items-center gap-1.5 text-[10px] font-mono-tech uppercase tracking-wider flex-shrink-0"
                  title="Stop streaming"
                  aria-label="Stop query stream"
                >
                  <Square className="h-3 w-3 fill-current" />
                  <span className="hidden sm:inline">Stop</span>
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!query.trim()}
                  className="p-2 bg-[var(--ink-bright)] text-[var(--paper)] hover:bg-[var(--accent)] transition-all disabled:opacity-20 flex-shrink-0"
                  title="Run Query (Enter)"
                  aria-label="Run query"
                >
                  <CornerDownLeft className="h-3.5 w-3.5" />
                </button>
              )}
            </form>
          </div>
        </footer>

      </div>

      {/* Global Modals */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        health={health}
        selectedModel={selectedModel}
        onSave={(newModel) => {
          setSelectedModel(newModel);
          localStorage.setItem('geminiModel', newModel);
          void fetchHealthAndSchema();
          showToast('Configuration updated.', 'info');
        }}
      />

      <KeyboardShortcutsModal
        isOpen={isShortcutsOpen}
        onClose={() => setIsShortcutsOpen(false)}
      />

      <UploadDatasetModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onUploadSuccess={(tableName) => {
          setIsUploadOpen(false);
          showToast(`Ingested table '${tableName}'. Ready for querying!`, 'success');
          fetchHealthAndSchema();
          handleSelectQuery(`Analyze records and key statistics from ${tableName}`);
        }}
      />

    </div>
  );
};

export default App;
