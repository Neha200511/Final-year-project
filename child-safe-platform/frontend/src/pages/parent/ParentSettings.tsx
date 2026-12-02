import React, { useState, useEffect } from 'react';
import { api } from '../../services/api';
import { GlassCard } from '../../components/common/GlassCard';
import { LoadingSpinner } from '../../components/common/States';
import { Settings, Shield, Bell, Clock, Sliders, Check, AlertCircle } from 'lucide-react';

export const ParentSettings: React.FC = () => {
  const [sensitivity, setSensitivity] = useState<'low' | 'balanced' | 'high'>('balanced');
  const [threshold, setThreshold] = useState<number>(60);
  const [realtimeAlerts, setRealtimeAlerts] = useState<boolean>(true);
  const [cooldown, setCooldown] = useState<number>(30);
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let active = true;
    const loadSettings = async () => {
      try {
        setLoading(true);
        const res = await api.get('/parent/settings');
        if (!active) return;
        const data = res.data || {};
        if (data.sensitivity === 'low' || data.sensitivity === 'balanced' || data.sensitivity === 'high') {
          setSensitivity(data.sensitivity);
        }
        if (typeof data.alert_threshold === 'number') {
          setThreshold(data.alert_threshold);
        }
        if (typeof data.realtime_alerts === 'boolean') {
          setRealtimeAlerts(data.realtime_alerts);
        }
        if (typeof data.alert_cooldown_minutes === 'number') {
          setCooldown(data.alert_cooldown_minutes);
        }
      } catch (err) {
        console.error('Failed to load parent settings', err);
        if (active) setError('Could not load saved settings. Showing defaults.');
      } finally {
        if (active) setLoading(false);
      }
    };
    loadSettings();
    return () => {
      active = false;
    };
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSaved(false);
    try {
      setSaving(true);
      await api.put('/parent/settings', {
        sensitivity,
        alert_threshold: threshold,
        realtime_alerts: realtimeAlerts,
        alert_cooldown_minutes: cooldown,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 3500);
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Failed to save monitoring settings.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return <LoadingSpinner size="lg" text="Loading parental monitoring settings..." />;
  }

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <div className="pb-4 border-b border-white/10">
        <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight flex items-center gap-2">
          <Settings className="w-5 h-5 text-cyan-400" />
          <span>Parental Monitoring Settings</span>
        </h1>
        <p className="text-xs text-slate-400">
          Configure risk detection sensitivity, threshold bounds, and alert notification policies.
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-5">
        {/* Risk Sensitivity */}
        <GlassCard className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">Detection Engine Sensitivity</h2>
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Controls how aggressively pattern convergence and power dynamics trigger risk elevation.
          </p>
          <div className="grid grid-cols-3 gap-3 pt-1">
            {(['low', 'balanced', 'high'] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setSensitivity(s)}
                className={`py-2 px-3 rounded-xl capitalize text-xs font-semibold border transition-all cursor-pointer ${
                  sensitivity === s
                    ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/50 shadow-[0_0_12px_rgba(0,168,255,0.2)]'
                    : 'bg-white/[0.02] text-slate-400 border-white/10 hover:bg-white/[0.05]'
                }`}
              >
                {s} Mode
              </button>
            ))}
          </div>
        </GlassCard>

        {/* Severity Threshold */}
        <GlassCard className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">Parent Alert Severity Cutoff</h2>
          </div>
          <p className="text-xs text-slate-400 leading-relaxed">
            Minimum composite risk index score required before triggering an immediate notification to the parent dashboard.
          </p>
          <div className="flex items-center gap-4">
            <input
              type="range"
              min="30"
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
            <span>30% (Moderate)</span>
            <span>60% (High - Recommended)</span>
            <span>80% (Critical Only)</span>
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
              <Check className="w-4 h-4 shrink-0" />
              <span>Monitoring policies saved successfully.</span>
            </span>
          )}
          <button
            type="submit"
            disabled={saving}
            className="ml-auto px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 hover:from-blue-500 hover:to-cyan-400 text-white font-semibold text-xs shadow-md transition-all cursor-pointer disabled:opacity-50"
          >
            {saving ? 'Saving Settings...' : 'Apply Settings'}
          </button>
        </div>
      </form>
    </div>
  );
};
