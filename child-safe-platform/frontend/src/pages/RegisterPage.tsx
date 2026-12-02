import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { ChildOption, UserRole } from '../types';
import { api } from '../services/api';
import { Shield, Lock, Mail, User as UserIcon, ArrowRight, AlertCircle, Eye, EyeOff } from 'lucide-react';
import { GlassCard } from '../components/common/GlassCard';

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const { register, selectedRoleForLogin } = useAuth();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const initialRole: UserRole = selectedRoleForLogin === 'CHILD' ? 'CHILD' : 'CONTACT';
  const [role, setRole] = useState<UserRole>(initialRole);
  const [childrenList, setChildrenList] = useState<ChildOption[]>([]);
  const [childrenLoading, setChildrenLoading] = useState(false);
  const [selectedChildId, setSelectedChildId] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loadChildren = async () => {
      try {
        setChildrenLoading(true);
        const res = await api.get('/auth/children');
        if (active) {
          setChildrenList(res.data?.children || []);
        }
      } catch (err) {
        console.error('Failed to load children list', err);
      } finally {
        if (active) {
          setChildrenLoading(false);
        }
      }
    };
    loadChildren();
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name || !email || !password) {
      setError('All fields are required.');
      return;
    }

    if (password.length < 6) {
      setError('Password must be at least 6 characters long.');
      return;
    }

    if (role === 'CONTACT' && childrenList.length > 0 && !selectedChildId) {
      setError('Please select which child you are registering as a friend of.');
      return;
    }

    try {
      setLoading(true);
      setError(null);
      const user = await register(
        name,
        email,
        password,
        role,
        role === 'CONTACT' ? selectedChildId || undefined : undefined
      );
      if (user.role === 'PARENT') navigate('/parent');
      else if (user.role === 'CHILD') navigate('/child');
      else navigate('/contact');
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      let msg = 'Registration failed. Email may already be in use.';
      if (typeof detail === 'string') {
        msg = detail;
      } else if (Array.isArray(detail) && detail.length > 0) {
        const item = detail[0];
        msg = typeof item === 'string' ? item : item?.msg || 'Invalid data provided.';
      }
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0a0a0f] text-slate-100 flex flex-col justify-center items-center p-6 cyber-bg">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <div className="w-12 h-12 rounded-xl bg-gradient-to-tr from-cyan-500 to-blue-600 flex items-center justify-center mx-auto mb-3 shadow-[0_0_20px_rgba(0,168,255,0.3)]">
            <Shield className="w-6 h-6 text-white" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white mb-1">
            Create Account
          </h1>
          <p className="text-xs text-slate-400">
            Register a new profile in the Child-Safe platform
          </p>
        </div>

        <GlassCard glow="blue" className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-red-400" />
                <span>{error}</span>
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Full Name
              </label>
              <div className="relative">
                <UserIcon className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Alice Smith"
                  required
                  className="w-full glass-input rounded-xl pl-9 pr-4 py-2.5 text-xs text-slate-100 placeholder:text-slate-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Email Address
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
                  required
                  className="w-full glass-input rounded-xl pl-9 pr-4 py-2.5 text-xs text-slate-100 placeholder:text-slate-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3 top-3" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                  required
                  minLength={6}
                  className="w-full glass-input rounded-xl pl-9 pr-10 py-2.5 text-xs text-slate-100 placeholder:text-slate-500"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-2.5 text-slate-400 hover:text-cyan-400 transition-colors cursor-pointer"
                  title={showPassword ? 'Hide password' : 'Show password'}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              <p className="text-[10px] text-slate-500 mt-1">Must be at least 6 characters</p>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Account Role
              </label>
              <select
                value={role}
                onChange={(e) => {
                  const nextRole = e.target.value as UserRole;
                  setRole(nextRole);
                  if (nextRole !== 'CONTACT') {
                    setSelectedChildId('');
                  }
                }}
                className="w-full glass-input rounded-xl px-4 py-2.5 text-xs text-slate-100 bg-[#0a0a0f]"
              >
                <option value="CONTACT">Contact / Friend</option>
                <option value="CHILD">Child</option>
              </select>
              <p className="text-[10px] text-slate-500 mt-1">
                Only one pre-configured parent account is permitted; registration is for Children and Contacts.
              </p>
            </div>

            {role === 'CONTACT' && (
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">
                  Whose Friend? (Select Child)
                </label>
                <select
                  value={selectedChildId}
                  onChange={(e) => setSelectedChildId(e.target.value)}
                  required={childrenList.length > 0}
                  disabled={childrenLoading}
                  className="w-full glass-input rounded-xl px-4 py-2.5 text-xs text-slate-100 bg-[#0a0a0f]"
                >
                  <option value="">
                    {childrenLoading
                      ? 'Loading children...'
                      : childrenList.length === 0
                      ? 'No child accounts available'
                      : 'Select a child'}
                  </option>
                  {childrenList.map((child) => (
                    <option key={child._id} value={child._id}>
                      {child.name}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-cyan-500 hover:from-blue-500 hover:to-cyan-400 text-white font-semibold text-xs transition-all shadow-[0_0_15px_rgba(0,168,255,0.3)] disabled:opacity-50 cursor-pointer"
            >
              <span>{loading ? 'Creating account...' : 'Complete Registration'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        </GlassCard>

        <p className="text-center text-xs text-slate-500 mt-6">
          Already have an account?{' '}
          <Link to="/login" className="text-cyan-400 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
};
