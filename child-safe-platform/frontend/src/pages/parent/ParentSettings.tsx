import React, { useEffect, useState } from 'react';
import { api } from '../../services/api';
import { GlassCard } from '../../components/common/GlassCard';
import { LoadingSpinner } from '../../components/common/States';
import { Settings, Shield, Bell, Clock, Sliders, Check, AlertCircle, Database } from 'lucide-react';

type SensitivityMode = 'low' | 'moderate' | 'high';

interface BackendPolicy {
  sensitivity: SensitivityMode;
  alert_threshold: number;
  realtime_alerts: boolean;
  alert_cooldown_minutes: number;
  risk_thresholds: {
    safe: number;
    moderate: number;
    high: number;
    critical: number;
  };
  risk_weights: Record<string, number>;
  rule_floor_min: number;
  ml_conf_min: number;
  rule_boost: number;
  settings_file?: string;
}

const MODE_INFO: Record<
  SensitivityMode,
  { title: string; subtitle: string; defaultCutoff: number; badge: string }
> = {
  low: {
    title: 'Low Sensitivity',
    subtitle: 'Chill mode — ignores mild banter; only high-level risks (60+) trigger alerts.',
    defaultCutoff: 60,
    badge: 'Chill',
  },
  moderate: {
    title: 'Moderate Sensitivity',
    subtitle: 'Balanced mode — standard protection across rules, ML, context, and trends.',
    defaultCutoff: 35,
    badge: 'Balanced',
  },
  high: {
    title: 'High Sensitivity',
    subtitle: 'Strict mode — even slight/minute threats are elevated to Moderate and alerted.',
    defaultCutoff: 18,
    badge: 'Minute Details',
  },
};

export const ParentSettings: React.FC = () => {
  const [sensitivity, setSensitivity] = useState<SensitivityMode>('moderate');
  const [threshold, setThreshold] = useState<number>(35);
  const [realtimeAlerts, setRealtimeAlerts] = useState<boolean>(true);
  const [cooldown, setCooldown] = useState<number>(30);
  const [backendPolicy, setBackendPolicy] = useState<BackendPolicy | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [saved, setSaved] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const applyResponse = (data: BackendPolicy) => {
    const mode = (['low', 'moderate', 'high'].includes(data.sensitivity)
      ? data.sensitivity
      : 'moderate') as SensitivityMode;
    setSensitivity(mode);
    setThreshold(data.alert_threshold ?? MODE_INFO[mode].defaultCutoff);
    setRealtimeAlerts(data.realtime_alerts ?? true);
    setCooldown(data.alert_cooldown_minutes ?? 30);
    setBackendPolicy(data);
  };

  useEffect(() => {
    let active = true;
    const loadSettings = async () => {
      try {
        setLoading(true);
        const res = await api.get('/parent/settings');
        if (active && res.data) {
          applyResponse(res.data);
        }
      } catch (err) {
        console.error('Failed to load parent settings', err);
        if (active) setError('Could not load backend settings.');
      } finally {
        if (active) setLoading(false);
      }
    };
    loadSettings();
    return () => {
      active = false;
    };
  }, []);

  const persistSettings = async (
    nextSensitivity: SensitivityMode,
    nextThreshold: number,
    nextRealtime: boolean,
    nextCooldown: number
  ) => {
    try {
      setSaving(true);
      setError(null);
      const res = await api.put('/parent/settings', {
        sensitivity: nextSensitivity,
        alert_threshold: nextThreshold,
        realtime_alerts: nextRealtime,
        alert_cooldown_minutes: nextCooldown,
      });
      if (res.data) {
        applyResponse(res.data);
      }
      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to update backend settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleSelectMode = async (mode: SensitivityMode) => {
    const nextCutoff = MODE_INFO[mode].defaultCutoff;
    setSensitivity(mode);
    setThreshold(nextCutoff);
    await persistSettings(mode, nextCutoff, realtimeAlerts, cooldown);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await persistSettings(sensitivity, threshold, realtimeAlerts, cooldown);
  };

  if (loading) {
    return <LoadingSpinner size="lg" text="Loading monitoring policy..." />;
  }

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <div className="pb-4 border-b border-white/10">
        <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight flex items-center gap-2">
          <Settings className="w-5 h-5 text-cyan-400" />
          <span>Parental Monitoring Sensitivity</span>
        </h1>
        <p className="text-xs text-slate-400">
          Switch between Low, Moderate, and High sensitivity to update backend thresholds and detection rules live.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-5">
        {/* Risk Sensitivity Modes */}
        <GlassCard className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-cyan-400" />
              <h2 className="text-sm font-semibold text-white">Detection Engine Sensitivity</h2>
            </div>
            {saving && <span className="text-[11px] font-mono text-cyan-400">Syncing to backend...</span>}
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Changing the mode immediately updates the backend config file and active risk engine thresholds.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
            {(['low', 'moderate', 'high'] as const).map((mode) => {
              const info = MODE_INFO[mode];
              const isSelected = sensitivity === mode;
              return (
                <button
                  key={mode}
                  type="button"
                  disabled={saving}
                  onClick={() => handleSelectMode(mode)}
                  className={`p-3.5 rounded-xl text-left border transition-all cursor-pointer disabled:opacity-60 ${
                    isSelected
                      ? 'bg-cyan-500/15 text-cyan-200 border-cyan-500/50 shadow-[0_0_15px_rgba(0,168,255,0.2)]'
                      : 'bg-white/[0.02] text-slate-300 border-white/10 hover:bg-white/[0.05]'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-bold">{info.title}</span>
                    <span
                      className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                        isSelected ? 'bg-cyan-500/30 text-cyan-200' : 'bg-white/5 text-slate-400'
                      }`}
                    >
                      {info.badge}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 leading-snug">{info.subtitle}</p>
                </button>
              );
            })}
          </div>
        </GlassCard>

        {/* Severity Threshold Slider */}
        <GlassCard className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">Parent Alert Severity Cutoff</h2>
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Minimum composite risk score required before triggering an alert to the parent dashboard.
          </p>
          <div className="flex items-center gap-4">
            <input
              type="range"
              min="15"
              max="80"
              step="5"
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value))}
              className="flex-1 accent-cyan-400 cursor-pointer"
            />
            <span className="font-mono font-bold text-sm text-cyan-300 px-3 py-1 rounded-lg bg-black/40 border border-white/10">
              {threshold}%
            </span>
          </div>
          <div className="flex justify-between text-[11px] text-slate-500 font-mono">
            <span>18% (High / Minute)</span>
            <span>35% (Moderate)</span>
            <span>60% (Low / Chill)</span>
            <span>80% (Critical)</span>
          </div>
        </GlassCard>

        {/* Cooldown & Realtime */}
        <GlassCard className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Bell className="w-4 h-4 text-cyan-400" />
              <div>
                <h3 className="text-sm font-semibold text-white">Real-Time WebSocket Push Alerts</h3>
                <p className="text-xs text-slate-400">Receive instant pop-up notifications when a peer channel is flagged</p>
              </div>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={realtimeAlerts}
                onChange={(e) => setRealtimeAlerts(e.target.checked)}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-slate-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-cyan-500" />
            </label>
          </div>

          <div className="pt-3 border-t border-white/5 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-cyan-400" />
              <div>
                <h3 className="text-sm font-semibold text-white">Alert Deduplication Cooldown</h3>
                <p className="text-xs text-slate-400">Suppresses repeated identical alerts for the same conversation</p>
              </div>
            </div>
            <div className="flex items-center gap-1.5 font-mono text-xs">
              <input
                type="number"
                value={cooldown}
                onChange={(e) => setCooldown(Number(e.target.value))}
                min="5"
                max="120"
                className="w-16 glass-input rounded-lg p-1.5 text-center text-white"
              />
              <span className="text-slate-400">mins</span>
            </div>
          </div>
        </GlassCard>

        {/* Live Backend Values Preview */}
        {backendPolicy && (
          <GlassCard className="p-5 space-y-3 bg-white/[0.01]">
            <div className="flex items-center gap-2">
              <Database className="w-4 h-4 text-emerald-400" />
              <h3 className="text-xs font-semibold text-white uppercase tracking-wider font-mono">
                Active Backend Values (Synced)
              </h3>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/5">
                <div className="text-[10px] text-slate-500">SAFE Max</div>
                <div className="text-emerald-400 font-bold">0 – {backendPolicy.risk_thresholds.safe}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/5">
                <div className="text-[10px] text-slate-500">MODERATE</div>
                <div className="text-amber-400 font-bold">
                  {backendPolicy.risk_thresholds.safe + 1} – {backendPolicy.risk_thresholds.moderate}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/5">
                <div className="text-[10px] text-slate-500">Rule Floor / Boost</div>
                <div className="text-cyan-400 font-bold">
                  ≥{backendPolicy.rule_floor_min} ({backendPolicy.rule_boost}x)
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-black/30 border border-white/5">
                <div className="text-[10px] text-slate-500">ML Min Conf</div>
                <div className="text-purple-400 font-bold">{Math.round(backendPolicy.ml_conf_min * 100)}%</div>
              </div>
            </div>
            <p className="text-[11px] font-mono text-slate-500 truncate">
              Persisted to DB + {backendPolicy.settings_file || 'data/monitoring_settings.json'}
            </p>
          </GlassCard>
        )}

        {/* Submit */}
        <div className="flex items-center justify-between gap-3 pt-2">
          {error && (
            <span className="inline-flex items-center gap-1.5 text-xs text-red-400 font-mono">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </span>
          )}
          {saved && !error && (
            <span className="inline-flex items-center gap-1.5 text-xs text-emerald-400 font-mono">
              <Check className="w-4 h-4" />
              <span>Backend policy updated and persisted.</span>
            </span>
          )}
          <button
            type="submit"
            disabled={saving}
            className="ml-auto px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 hover:from-blue-500 hover:to-cyan-400 text-white font-semibold text-xs shadow-md transition-all cursor-pointer disabled:opacity-60"
          >
            {saving ? 'Saving...' : 'Apply Settings'}
          </button>
        </div>
      </form>
    </div>
  );
};
