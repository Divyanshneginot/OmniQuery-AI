import React from 'react';
import { Settings, Sun, Moon, Menu, Share2, Download, Layers, LayoutDashboard, Terminal, Keyboard } from 'lucide-react';
import type { HealthResponse, ThemeMode, ActiveView } from '../types';

interface TopBarProps {
  health: HealthResponse | null;
  activeTemplate?: string;
  onSelectTemplate?: (template: string) => void;
  activeTitle?: string;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenSettings: () => void;
  onOpenShortcuts?: () => void;
  selectedModel?: string;
  isSidebarCollapsed?: boolean;
  onToggleSidebar?: () => void;
  onShare?: () => void;
  onExport?: () => void;
  lastLatency?: number;
  activeView?: ActiveView;
  onSelectView?: (view: ActiveView) => void;
  pinnedCount?: number;
}

export const TopBar: React.FC<TopBarProps> = ({
  health,
  activeTemplate = 'saas',
  onSelectTemplate,
  activeTitle = 'Autonomous BI & Data Analyst',
  theme,
  onToggleTheme,
  onOpenSettings,
  onOpenShortcuts,
  selectedModel,
  isSidebarCollapsed = false,
  onToggleSidebar,
  onShare,
  onExport,
  lastLatency,
  activeView = 'workbench',
  onSelectView,
  pinnedCount = 0
}) => {
  return (
    <header className="h-14 border-b border-[var(--line)] bg-[var(--paper)]/95 backdrop-blur-xl px-4 sm:px-6 flex items-center justify-between text-xs select-none sticky top-0 z-20 transition-colors">
      
      {/* Left: Sidebar Toggle, Wordmark & Context */}
      <div className="flex items-center gap-3.5">
        {onToggleSidebar && (
          <button
            onClick={onToggleSidebar}
            aria-expanded={!isSidebarCollapsed}
            className="p-1.5 border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel)] text-[var(--muted)] hover:text-[var(--ink-bright)] transition-all"
            title={isSidebarCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
            aria-label="Toggle navigation sidebar"
          >
            <Menu className="h-3.5 w-3.5" />
          </button>
        )}

        <div className="flex items-center gap-3">
          <a href="#top" className="font-semibold tracking-[-0.05em] text-sm text-[var(--ink)] flex items-center gap-0.5">
            <span className="text-[var(--accent)] font-bold">omni</span>query
            <span className="text-[var(--muted)] ml-1 font-mono-tech text-[11px]">↗</span>
          </a>
          <span className="text-[var(--line-strong)] hidden sm:inline">/</span>
          <span className="font-mono-tech text-[10px] tracking-[0.12em] uppercase text-[var(--muted)] hidden sm:inline truncate max-w-[200px]">
            {activeTitle}
          </span>
        </div>

        {/* View Switcher: Workbench vs Executive Canvas */}
        {onSelectView && (
          <div className="flex items-center border border-[var(--line)] bg-[var(--panel)] p-0.5 ml-1">
            <button
              onClick={() => onSelectView('workbench')}
              className={`px-2 py-1 font-mono-tech text-[10px] uppercase tracking-wider transition-all flex items-center gap-1 ${
                activeView === 'workbench'
                  ? 'bg-[var(--ink-bright)] text-[var(--paper)] font-semibold'
                  : 'text-[var(--muted)] hover:text-[var(--ink-bright)]'
              }`}
              title="Studio Analytical Workbench"
            >
              <Terminal className="h-3 w-3" />
              <span className="hidden sm:inline">Workbench</span>
            </button>
            <button
              onClick={() => onSelectView('dashboard')}
              className={`px-2 py-1 font-mono-tech text-[10px] uppercase tracking-wider transition-all flex items-center gap-1.5 ${
                activeView === 'dashboard'
                  ? 'bg-[var(--accent)] text-[var(--paper)] font-semibold'
                  : 'text-[var(--muted)] hover:text-[var(--ink-bright)]'
              }`}
              title="Executive Dashboard Canvas"
            >
              <LayoutDashboard className="h-3 w-3" />
              <span className="hidden sm:inline">Canvas</span>
              <span className={`px-1 py-0.2 text-[9px] font-mono-tech ${
                activeView === 'dashboard'
                  ? 'bg-[var(--paper)] text-[var(--accent)] font-bold'
                  : 'bg-[var(--panel-input)] text-[var(--muted)] border border-[var(--line)]'
              }`}>
                [{pinnedCount}]
              </span>
            </button>
          </div>
        )}
      </div>

      {/* Center Template Switcher / Instrument Tag */}
      <div className="hidden md:flex items-center gap-2 font-mono-tech text-[10px] tracking-[0.14em] uppercase text-[var(--muted)]">
        {onSelectTemplate && (
          <div className="flex items-center border border-[var(--line)] bg-[var(--panel)] p-0.5">
            <span className="px-2 py-1 text-[var(--muted)] flex items-center gap-1">
              <Layers className="h-3 w-3 text-[var(--accent)]" />
              <span>TEMPLATE:</span>
            </span>
            {['saas', 'ecommerce', 'telemetry'].map((tmpl) => (
              <button
                key={tmpl}
                onClick={() => onSelectTemplate(tmpl)}
                className={`px-2 py-1 transition-all ${
                  activeTemplate.toLowerCase() === tmpl
                    ? 'bg-[var(--accent)] text-[var(--paper)] font-semibold'
                    : 'text-[var(--muted)] hover:text-[var(--ink-bright)]'
                }`}
              >
                {tmpl.toUpperCase()}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Right Controls */}
      <div className="flex items-center gap-2 sm:gap-2.5">
        
        {lastLatency !== undefined && (
          <div className="hidden lg:flex items-center gap-1.5 px-2 py-1 text-[10px] font-mono-tech tabular-nums tracking-wider uppercase text-[var(--accent)] bg-[var(--panel)] border border-[var(--accent-border)]">
            <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)] neon-dot animate-pulse" />
            <span>{lastLatency.toFixed(1)}ms</span>
          </div>
        )}
        
        <div className="flex items-center gap-2 text-[10px] font-mono-tech tracking-wider uppercase text-[var(--muted)] bg-[var(--panel)] px-2.5 py-1 border border-[var(--line)]">
          <span className="relative flex h-2 w-2">
            <span className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${health?.status === 'healthy' ? 'bg-[var(--accent)]' : 'bg-[var(--gold)]'}`} />
            <span className={`relative inline-flex rounded-full h-2 w-2 ${health?.status === 'healthy' ? 'bg-[var(--accent)] neon-dot' : 'bg-[var(--gold)]'}`} />
          </span>
          <span className="truncate max-w-[160px] text-[var(--ink)]">
            {health?.status === 'healthy'
              ? `DUCKDB · ${health.storage_mode === 'disk' ? 'DISK' : 'MEM'}`
              : 'OFFLINE'}
          </span>
        </div>

        {(selectedModel || health?.model) && (
          <span className="hidden xl:inline-flex items-center px-2 py-1 text-[9px] font-mono-tech uppercase tracking-wider text-[var(--accent)] bg-[var(--accent-muted)] border border-[var(--accent-border)] truncate max-w-[150px]" title="Active Gemini model">
            {(selectedModel || health?.model || '').replace(/^gemini-/, '')}
          </span>
        )}

        {/* Share Button */}
        {onShare && (
          <button
            onClick={onShare}
            className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 text-[10px] font-mono-tech tracking-wider uppercase text-[var(--muted)] hover:text-[var(--ink-bright)] border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel)] transition-all hover:-translate-y-0.5"
            title="Share report link"
          >
            <Share2 className="h-3 w-3 text-[var(--accent)]" />
            <span>Share</span>
          </button>
        )}

        {/* Export Button */}
        {onExport && (
          <button
            onClick={onExport}
            className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 text-[10px] font-mono-tech tracking-wider uppercase text-[var(--muted)] hover:text-[var(--ink-bright)] border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel)] transition-all hover:-translate-y-0.5"
            title="Export query data"
          >
            <Download className="h-3 w-3 text-[var(--accent)]" />
            <span>Export</span>
          </button>
        )}

        {/* Theme Toggle (Sun / Moon) */}
        <button
          onClick={onToggleTheme}
          className="p-1.5 border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel)] text-[var(--muted)] hover:text-[var(--ink-bright)] transition-all"
          title={theme === 'dark' ? "Switch to Light Mode" : "Switch to Dark Mode"}
          aria-label="Toggle color theme"
        >
          {theme === 'dark' ? (
            <Sun className="h-3.5 w-3.5 text-[var(--accent)]" />
          ) : (
            <Moon className="h-3.5 w-3.5 text-[var(--ink)]" />
          )}
        </button>

        {onOpenShortcuts && (
          <button
            onClick={onOpenShortcuts}
            className="hidden sm:flex p-1.5 border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel)] text-[var(--muted)] hover:text-[var(--ink-bright)] transition-all"
            title="Keyboard shortcuts (?)"
            aria-label="Keyboard shortcuts"
          >
            <Keyboard className="h-3.5 w-3.5" />
          </button>
        )}

        {/* Settings Button */}
        <button
          onClick={onOpenSettings}
          className="p-1.5 border border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel)] text-[var(--muted)] hover:text-[var(--ink-bright)] transition-all"
          title="Configure Engine & API Settings"
          aria-label="Settings"
        >
          <Settings className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  );
};
