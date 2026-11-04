import React, { useState } from 'react';
import { useParentChild } from '../../context/ParentChildContext';
import { StatusBadge } from '../common/StatusBadge';
import { UserPlus, Shield, Check, X, Sparkles, AlertCircle } from 'lucide-react';
import clsx from 'clsx';

export const ChildSwitcher: React.FC = () => {
  const { children, selectedChildId, setSelectedChildId, linkChild, loadingChildren } = useParentChild();
  const [showLinkModal, setShowLinkModal] = useState(false);
  const [emailInput, setEmailInput] = useState('');
  const [linking, setLinking] = useState(false);
  const [linkError, setLinkError] = useState('');
  const [linkSuccess, setLinkSuccess] = useState(false);

  const handleLinkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!emailInput.trim()) return;
    setLinking(true);
    setLinkError('');
    setLinkSuccess(false);

    const res = await linkChild(emailInput.trim());
    setLinking(false);
    if (res.success) {
      setLinkSuccess(true);
      setEmailInput('');
      setTimeout(() => {
        setShowLinkModal(false);
        setLinkSuccess(false);
      }, 1500);
    } else {
      setLinkError(res.message || 'Failed to link child account');
    }
  };

  if (loadingChildren && children.length === 0) {
    return (
      <div className="flex items-center gap-2 p-3 glass-card rounded-xl border-white/5 animate-pulse">
        <div className="w-8 h-8 rounded-full bg-slate-800" />
        <div className="h-4 w-28 bg-slate-800 rounded" />
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Header and Child Switcher Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-cyan-400" />
          <span className="text-xs font-mono font-semibold text-slate-300 uppercase tracking-wider">
            Monitoring Target:
          </span>
          <span className="text-xs text-slate-400 font-mono">
            ({children.length} {children.length === 1 ? 'Child' : 'Children'} Linked)
          </span>
        </div>

        <button
          onClick={() => {
            setShowLinkModal(true);
            setLinkError('');
            setLinkSuccess(false);
          }}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/30 text-cyan-300 hover:text-cyan-200 text-xs font-medium transition-all duration-200 cursor-pointer shadow-[0_0_10px_rgba(0,168,255,0.1)] self-start sm:self-auto"
        >
          <UserPlus className="w-3.5 h-3.5" />
          <span>+ Link Another Child</span>
        </button>
      </div>

      {/* Child Switcher Pills / Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {children.map((child) => {
          const isSelected = child._id === selectedChildId || child.child_id === selectedChildId;
          const isOnline = child.status === 'online';

          return (
            <button
              key={child._id}
              onClick={() => setSelectedChildId(child._id)}
              className={clsx(
                'group relative flex items-center justify-between p-3.5 rounded-xl border text-left transition-all duration-200 cursor-pointer overflow-hidden backdrop-blur-md',
                isSelected
                  ? 'bg-gradient-to-r from-blue-900/40 via-cyan-950/30 to-purple-950/30 border-cyan-500/50 shadow-[0_0_20px_rgba(0,168,255,0.2)] ring-1 ring-cyan-500/30'
                  : 'bg-slate-900/50 hover:bg-slate-900/80 border-white/10 hover:border-white/20'
              )}
            >
              {/* Active selection accent line */}
              {isSelected && (
                <div className="absolute top-0 left-0 right-0 h-0.5 bg-gradient-to-r from-cyan-400 to-blue-500 shadow-[0_0_8px_#00a8ff]" />
              )}

              <div className="flex items-center gap-3 min-w-0">
                {/* Child Avatar with online status */}
                <div className="relative shrink-0">
                  <div
                    className={clsx(
                      'w-10 h-10 rounded-full flex items-center justify-center font-bold text-sm border transition-colors',
                      isSelected
                        ? 'bg-cyan-500/20 text-cyan-300 border-cyan-400/40 shadow-[0_0_12px_rgba(0,168,255,0.3)]'
                        : 'bg-slate-800 text-slate-300 border-white/10 group-hover:border-white/20'
                    )}
                  >
                    {child.name.charAt(0).toUpperCase()}
                  </div>
                  <span
                    className={clsx(
                      'absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full border-2 border-slate-950',
                      isOnline ? 'bg-emerald-400' : 'bg-slate-600'
                    )}
                    title={isOnline ? 'Online' : 'Offline'}
                  />
                </div>

                {/* Child Info */}
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="font-semibold text-sm text-white truncate group-hover:text-cyan-200 transition-colors">
                      {child.name}
                    </span>
                    {isSelected && (
                      <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                        Active
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-400 font-mono truncate">{child.email}</p>
                </div>
              </div>

              {/* Status and Risk Pill */}
              <div className="text-right shrink-0 ml-2">
                <StatusBadge severity={child.safety_status} size="sm" />
                <div className="text-[10px] font-mono text-slate-400 mt-1">
                  Risk: <span className="font-semibold text-slate-200">{child.overall_risk_score}</span>
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Link Child Modal */}
      {showLinkModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fadeIn">
          <div className="w-full max-w-md p-6 glass-card border-white/10 rounded-2xl space-y-4 shadow-2xl relative">
            <button
              onClick={() => setShowLinkModal(false)}
              className="absolute top-4 right-4 p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>

            <div className="flex items-center gap-2.5">
              <div className="p-2.5 rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                <UserPlus className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-lg font-bold text-white tracking-tight">Link Another Child</h3>
                <p className="text-xs text-slate-400">Pair an existing child account to your dashboard</p>
              </div>
            </div>

            <form onSubmit={handleLinkSubmit} className="space-y-4 pt-2">
              <div>
                <label className="block text-xs font-mono text-slate-300 mb-1.5">Child's Registered Email</label>
                <input
                  type="email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  placeholder="e.g. child2@example.com"
                  required
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900/80 border border-white/10 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 font-mono transition-all"
                />
                <p className="text-[11px] text-slate-500 mt-1">
                  Tip: Use demo account <span className="text-cyan-400 font-mono">child2@example.com</span> for Child B.
                </p>
              </div>

              {linkError && (
                <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-red-300 text-xs flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{linkError}</span>
                </div>
              )}

              {linkSuccess && (
                <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
                  <Check className="w-4 h-4 shrink-0" />
                  <span>Child account successfully linked!</span>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowLinkModal(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-slate-400 hover:text-white hover:bg-white/5 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={linking || linkSuccess}
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-semibold text-xs transition-all shadow-[0_0_15px_rgba(0,168,255,0.25)] cursor-pointer disabled:opacity-50"
                >
                  {linking ? 'Linking Account...' : 'Link Child'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
