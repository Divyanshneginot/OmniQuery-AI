import React from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  AreaChart,
  Area,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid
} from 'recharts';
import {
  Trash2,
  ArrowUpRight,
  LayoutDashboard,
  Plus,
  Clock,
  Database,
  TrendingUp
} from 'lucide-react';
import type { PinnedDashboardCard } from '../types';

interface DashboardGridProps {
  cards: PinnedDashboardCard[];
  onRemoveCard: (id: string) => void;
  onClearAll: () => void;
  onDrilldown: (query: string) => void;
  onSwitchToWorkbench: () => void;
  activeTemplate?: string;
}

const PALETTE = ['#38bdf8', '#818cf8', '#34d399', '#fbbf24', '#f43f5e', '#a78bfa'];

const compactNumberFmt = new Intl.NumberFormat('en-US', {
  notation: 'compact',
  maximumFractionDigits: 1
});

const currencyFmt = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  notation: 'compact',
  maximumFractionDigits: 1
});

const formatCardValue = (val: number | string, keyName: string): string => {
  const num = Number(val);
  if (isNaN(num)) return String(val);
  const k = keyName.toLowerCase();
  if (/revenue|profit|amount|cost|spend|budget|gross/i.test(k)) return currencyFmt.format(num);
  if (/latency|ms|duration/i.test(k)) return `${num} ms`;
  if (/pct|percent|rate/i.test(k)) return `${num.toFixed(1)}%`;
  return Math.abs(num) >= 1000 ? compactNumberFmt.format(num) : num.toLocaleString();
};

const formatCardAxisTick = (val: unknown) => {
  const s = String(val ?? '');
  const clean = s.replace(/^\/(api|stream)\/v\d+\//, '/');
  return clean.length > 14 ? clean.slice(0, 12) + '…' : clean;
};

const MiniTooltip: React.FC<{ active?: boolean; payload?: any[]; label?: string }> = ({ active, payload, label }) => {
  if (active && payload && payload.length) {
    return (
      <div className="bg-[var(--panel-card)] border border-[var(--line)] p-2 text-[10px] shadow-lg font-mono-tech z-50">
        <p className="font-semibold text-[var(--ink-bright)] mb-1 pb-0.5 border-b border-[var(--line)]">
          {label}
        </p>
        {payload.map((entry: any, idx: number) => (
          <div key={idx} className="flex items-center justify-between gap-3 text-[var(--muted)] py-0.5">
            <span className="flex items-center gap-1">
              <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: entry.color || PALETTE[idx % PALETTE.length] }} />
              <span>{entry.name}:</span>
            </span>
            <span className="font-medium text-[var(--ink-bright)]">
              {formatCardValue(entry.value, entry.name)}
            </span>
          </div>
        ))}
      </div>
    );
  }
  return null;
};

export const DashboardGrid: React.FC<DashboardGridProps> = ({
  cards,
  onRemoveCard,
  onClearAll,
  onDrilldown,
  onSwitchToWorkbench,
  activeTemplate
}) => {
  const renderCardChart = (card: PinnedDashboardCard) => {
    const { chart_type, rows, columns, chart_spec } = card;

    if (!rows || rows.length === 0) {
      return (
        <div className="h-44 flex items-center justify-center text-[var(--muted-dim)] text-xs font-mono-tech border border-dashed border-[var(--line)] bg-[var(--panel-input)]">
          No records in card dataset
        </div>
      );
    }

    const xKey = chart_spec?.x_axis_key || columns[0] || 'category';
    const fallbackY = columns.length > 1 ? columns.slice(1, 3) : columns.slice(0, 1);
    const yKeys = chart_spec?.y_axis_keys && chart_spec.y_axis_keys.length > 0
      ? chart_spec.y_axis_keys
      : fallbackY;

    switch (chart_type) {
      case 'line':
        return (
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rows} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(150, 150, 150, 0.08)" />
                <XAxis dataKey={xKey} stroke="#94a3b8" tick={{ fill: '#64748b', fontSize: 9 }} tickFormatter={formatCardAxisTick} interval="preserveStartEnd" />
                <YAxis stroke="#94a3b8" tick={{ fill: '#64748b', fontSize: 9 }} tickFormatter={(v) => compactNumberFmt.format(Number(v))} width={35} />
                <Tooltip content={<MiniTooltip />} />
                {yKeys.map((k, i) => (
                  <Line
                    key={k}
                    type="monotone"
                    dataKey={k}
                    name={chart_spec?.series_names?.[i] || k.replace(/_/g, ' ')}
                    stroke={PALETTE[i % PALETTE.length]}
                    strokeWidth={2}
                    dot={rows.length < 15 ? { r: 2.5 } : false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        );

      case 'area':
        return (
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={rows} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
                <defs>
                  {yKeys.map((k, i) => (
                    <linearGradient key={k} id={`grad-card-${card.id}-${k}`} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={PALETTE[i % PALETTE.length]} stopOpacity={0.4} />
                      <stop offset="95%" stopColor={PALETTE[i % PALETTE.length]} stopOpacity={0.0} />
                    </linearGradient>
                  ))}
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(150, 150, 150, 0.08)" />
                <XAxis dataKey={xKey} stroke="#94a3b8" tick={{ fill: '#64748b', fontSize: 9 }} tickFormatter={formatCardAxisTick} interval="preserveStartEnd" />
                <YAxis stroke="#94a3b8" tick={{ fill: '#64748b', fontSize: 9 }} tickFormatter={(v) => compactNumberFmt.format(Number(v))} width={35} />
                <Tooltip content={<MiniTooltip />} />
                {yKeys.map((k, i) => (
                  <Area
                    key={k}
                    type="monotone"
                    dataKey={k}
                    name={chart_spec?.series_names?.[i] || k.replace(/_/g, ' ')}
                    stroke={PALETTE[i % PALETTE.length]}
                    fill={`url(#grad-card-${card.id}-${k})`}
                    strokeWidth={1.5}
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        );

      case 'pie': {
        const valueKey = yKeys[0] || columns[1] || columns[0];
        const pieData = rows.slice(0, 6).map(r => ({
          name: String(r[xKey] ?? ''),
          value: Number(r[valueKey]) || 0
        })).filter(d => d.value > 0);

        return (
          <div className="h-44 w-full flex items-center justify-center">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart margin={{ top: 5, right: 5, bottom: 5, left: 5 }}>
                <Tooltip content={<MiniTooltip />} />
                <Pie
                  data={pieData}
                  cx="50%"
                  cy="50%"
                  innerRadius={36}
                  outerRadius={65}
                  paddingAngle={3}
                  dataKey="value"
                >
                  {pieData.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={PALETTE[index % PALETTE.length]} stroke="transparent" />
                  ))}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
          </div>
        );
      }

      case 'metric_cards': {
        const metrics = chart_spec?.key_metrics && chart_spec.key_metrics.length > 0
          ? chart_spec.key_metrics.slice(0, 3)
          : [
              { label: 'Total Records', value: rows.length.toLocaleString() },
              { label: columns[0] || 'Metric', value: String(rows[0]?.[columns[0]] ?? 'N/A') }
            ];

        return (
          <div className="h-44 grid grid-cols-1 gap-2 p-1 overflow-y-auto">
            {metrics.map((m, idx) => (
              <div key={idx} className="p-2.5 border border-[var(--line)] bg-[var(--panel-input)] flex items-center justify-between">
                <div>
                  <span className="font-mono-tech text-[9px] uppercase tracking-wider text-[var(--muted)] block">
                    {m.label}
                  </span>
                  <span className="text-base font-semibold text-[var(--ink-bright)] tracking-tight">
                    {m.value}
                  </span>
                </div>
                <div className="p-1 border border-[var(--line)] text-[var(--accent)] bg-[var(--panel-card)]">
                  <TrendingUp className="h-3.5 w-3.5" />
                </div>
              </div>
            ))}
          </div>
        );
      }

      case 'table':
        return (
          <div className="h-44 overflow-auto border border-[var(--line)] bg-[var(--panel-input)] font-mono-tech text-[10px]">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[var(--line)] bg-[var(--panel)]">
                  {columns.slice(0, 3).map((col) => (
                    <th key={col} className="p-1.5 font-semibold text-[var(--muted)] uppercase tracking-wider truncate">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {rows.slice(0, 4).map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-[var(--panel-card)]">
                    {columns.slice(0, 3).map((col) => (
                      <td key={col} className="p-1.5 text-[var(--ink)] truncate max-w-[120px]">
                        {String(row[col] ?? '')}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );

      case 'bar':
      default:
        return (
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={rows} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(150, 150, 150, 0.08)" />
                <XAxis dataKey={xKey} stroke="#94a3b8" tick={{ fill: '#64748b', fontSize: 9 }} tickFormatter={formatCardAxisTick} interval="preserveStartEnd" />
                <YAxis stroke="#94a3b8" tick={{ fill: '#64748b', fontSize: 9 }} tickFormatter={(v) => compactNumberFmt.format(Number(v))} width={35} />
                <Tooltip content={<MiniTooltip />} />
                {yKeys.map((k, i) => (
                  <Bar
                    key={k}
                    dataKey={k}
                    name={chart_spec?.series_names?.[i] || k.replace(/_/g, ' ')}
                    fill={PALETTE[i % PALETTE.length]}
                    radius={[3, 3, 0, 0]}
                    maxBarSize={28}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        );
    }
  };

  const formatPinnedDate = (isoStr: string) => {
    try {
      const d = new Date(isoStr);
      if (isNaN(d.getTime())) return 'Recently';
      return d.toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    } catch {
      return 'Recently';
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn w-full">
      {/* Top Banner */}
      <div className="border border-[var(--line)] bg-[var(--panel-card)] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <div className="p-1.5 border border-[var(--line)] bg-[var(--panel-input)] text-[var(--accent)]">
              <LayoutDashboard className="h-4 w-4" />
            </div>
            <h2 className="text-sm sm:text-base font-semibold text-[var(--ink-bright)] tracking-tight">
              Executive Dashboard · Canvas
            </h2>
            <span className="font-mono-tech text-[10px] px-2 py-0.5 border border-[var(--line)] bg-[var(--panel-input)] text-[var(--accent)] font-medium">
              {cards.length} {cards.length === 1 ? 'Card' : 'Cards'} Pinned
            </span>
          </div>
          <p className="text-[11px] text-[var(--muted)] font-mono-tech">
            Curated executive telemetries, persistent OLAP snapshots, and real-time drilldowns.
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          {cards.length > 0 && (
            <button
              onClick={onClearAll}
              className="px-3 py-1.5 border border-[var(--line)] hover:border-[var(--coral)] text-[var(--muted)] hover:text-[var(--coral)] bg-[var(--panel-input)] font-mono-tech text-[10px] uppercase tracking-wider flex items-center gap-1.5 transition-colors"
              title="Clear all pinned cards from canvas"
            >
              <Trash2 className="h-3 w-3" />
              <span>Clear Canvas</span>
            </button>
          )}

          <button
            onClick={onSwitchToWorkbench}
            className="px-3.5 py-1.5 bg-[var(--ink-bright)] text-[var(--paper)] hover:bg-[var(--accent)] font-mono-tech text-[10px] uppercase tracking-wider font-semibold flex items-center gap-1.5 transition-all"
            title="Open workbench to run a new analysis"
          >
            <Plus className="h-3 w-3" />
            <span>New Studio Analysis</span>
          </button>
        </div>
      </div>

      {/* Empty State */}
      {cards.length === 0 ? (
        <div className="border border-dashed border-[var(--line-strong)] bg-[var(--panel-card)]/50 p-10 sm:p-16 text-center flex flex-col items-center justify-center space-y-4">
          <div className="p-4 border border-[var(--line)] bg-[var(--panel-input)] text-[var(--accent)] rounded-none">
            <LayoutDashboard className="h-8 w-8" />
          </div>
          <div className="space-y-1.5 max-w-md">
            <h3 className="text-sm sm:text-base font-semibold text-[var(--ink-bright)]">
              No Pinned Canvas Cards
            </h3>
            <p className="text-xs text-[var(--muted)] leading-relaxed">
              Pin high-leverage charts and analytical syntheses from your Studio Workbench to curate an autonomous executive canvas that persists across sessions.
            </p>
          </div>
          <button
            onClick={onSwitchToWorkbench}
            className="mt-2 px-4 py-2 border border-[var(--line-strong)] hover:border-[var(--accent)] bg-[var(--panel-card)] hover:bg-[var(--panel-input)] text-[var(--ink-bright)] font-mono-tech text-[11px] uppercase tracking-wider flex items-center gap-2 transition-all"
          >
            <Plus className="h-3.5 w-3.5 text-[var(--accent)]" />
            <span>Open Workbench</span>
          </button>
        </div>
      ) : (
        /* Pinned Cards Grid */
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {cards.map((card) => {
            const cardTitle = card.title || card.chart_spec?.title || 'Analytical Synthesis';
            return (
              <div
                key={card.id}
                className="border border-[var(--line)] hover:border-[var(--line-strong)] bg-[var(--panel-card)] flex flex-col justify-between transition-all group shadow-sm hover:shadow-md"
              >
                {/* Card Header */}
                <div className="p-4 border-b border-[var(--line)] space-y-2 bg-[var(--panel)]">
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-0.5 flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-mono-tech text-[9px] uppercase tracking-wider px-1.5 py-0.5 border border-[var(--line)] bg-[var(--panel-input)] text-[var(--accent)] font-semibold">
                          {card.chart_type}
                        </span>
                        {card.template && activeTemplate && card.template.toLowerCase() !== activeTemplate.toLowerCase() && (
                          <span className="font-mono-tech text-[9px] uppercase tracking-wider px-1.5 py-0.5 border border-[var(--coral)]/50 bg-[var(--coral)]/10 text-[var(--coral)] font-medium">
                            From {card.template.toUpperCase()}
                          </span>
                        )}
                        <span className="font-mono-tech text-[9px] text-[var(--muted)] flex items-center gap-1">
                          <Clock className="h-2.5 w-2.5" />
                          {formatPinnedDate(card.pinnedAt)}
                        </span>
                      </div>
                      <h4 className="text-xs sm:text-sm font-semibold text-[var(--ink-bright)] truncate pt-0.5" title={cardTitle}>
                        {cardTitle}
                      </h4>
                    </div>

                    <div className="flex items-center gap-1 flex-shrink-0">
                      <button
                        onClick={() => {
                          if (card.template && activeTemplate && card.template.toLowerCase() !== activeTemplate.toLowerCase()) return;
                          onDrilldown(card.user_query);
                        }}
                        disabled={Boolean(card.template && activeTemplate && card.template.toLowerCase() !== activeTemplate.toLowerCase())}
                        className={`p-1.5 border transition-colors ${
                          card.template && activeTemplate && card.template.toLowerCase() !== activeTemplate.toLowerCase()
                            ? 'opacity-40 cursor-not-allowed border-[var(--line)] bg-[var(--panel-input)] text-[var(--muted)]'
                            : 'border-[var(--line)] hover:border-[var(--accent)] bg-[var(--panel-input)] text-[var(--muted)] hover:text-[var(--accent)]'
                        }`}
                        title={
                          card.template && activeTemplate && card.template.toLowerCase() !== activeTemplate.toLowerCase()
                            ? `Requires ${card.template.toUpperCase()} template`
                            : 'Drill down in Studio Workbench'
                        }
                        aria-label="Drill down query"
                      >
                        <ArrowUpRight className="h-3 w-3" />
                      </button>
                      <button
                        onClick={() => onRemoveCard(card.id)}
                        className="p-1.5 border border-[var(--line)] hover:border-[var(--coral)] bg-[var(--panel-input)] text-[var(--muted)] hover:text-[var(--coral)] transition-colors"
                        title="Remove from Dashboard"
                        aria-label="Remove card"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>

                  {/* Query display pill */}
                  <div className="font-mono-tech text-[10px] text-[var(--ink)] bg-[var(--panel-input)] px-2 py-1 border border-[var(--line)] truncate" title={card.user_query}>
                    <span className="text-[var(--accent)] font-semibold mr-1">Q:</span>
                    {card.user_query}
                  </div>

                  {/* Executive Brief snippet */}
                  {card.chart_spec?.executive_summary && (
                    <p className="text-[11px] text-[var(--muted)] line-clamp-2 leading-relaxed font-normal pt-0.5">
                      {card.chart_spec.executive_summary}
                    </p>
                  )}
                </div>

                {/* Card Chart Canvas */}
                <div className="p-4 flex-1 flex flex-col justify-center">
                  {renderCardChart(card)}
                </div>

                {/* Card Footer */}
                <div className="px-4 py-2.5 border-t border-[var(--line)] bg-[var(--panel)] flex items-center justify-between font-mono-tech text-[9px] text-[var(--muted)] uppercase tracking-wider">
                  <span className="flex items-center gap-1">
                    <Database className="h-2.5 w-2.5 text-[var(--accent)]" />
                    {card.rows?.length || 0} Records
                  </span>

                  <div className="flex items-center gap-2">
                    {card.execution_time_ms !== undefined && (
                      <span className="text-[var(--accent)] font-medium">
                        {card.execution_time_ms} ms
                      </span>
                    )}
                    {card.template && activeTemplate && card.template.toLowerCase() !== activeTemplate.toLowerCase() ? (
                      <span className="text-[var(--muted)] text-[9px] cursor-not-allowed">
                        Switch to {card.template.toUpperCase()}
                      </span>
                    ) : (
                      <button
                        onClick={() => onDrilldown(card.user_query)}
                        className="text-[var(--ink-bright)] hover:text-[var(--accent)] hover:underline flex items-center gap-0.5"
                      >
                        <span>Drilldown</span>
                        <ArrowUpRight className="h-2.5 w-2.5" />
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
