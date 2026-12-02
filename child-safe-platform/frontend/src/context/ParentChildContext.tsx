import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';
import { ChildAccount } from '../types';
import { useAuth } from './AuthContext';
import { useSocket } from './SocketContext';

interface ParentChildContextType {
  children: ChildAccount[];
  selectedChildId: string | null;
  selectedChild: ChildAccount | null;
  setSelectedChildId: (childId: string) => void;
  loadingChildren: boolean;
  refreshChildren: () => Promise<void>;
  linkChild: (email: string) => Promise<{ success: boolean; message?: string }>;
}

const ParentChildContext = createContext<ParentChildContextType | undefined>(undefined);

export const ParentChildProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isParent } = useAuth();
  const { subscribe } = useSocket();
  const [childrenList, setChildrenList] = useState<ChildAccount[]>([]);
  const [selectedChildId, setSelectedChildIdState] = useState<string | null>(() => {
    return localStorage.getItem('parent_active_child_id') || null;
  });
  const [loadingChildren, setLoadingChildren] = useState(false);

  const fetchChildren = useCallback(async (silent = false) => {
    if (!isParent) return;
    try {
      if (!silent) setLoadingChildren(true);
      const res = await api.get('/parent/children');
      const kids: ChildAccount[] = res.data.children || [];
      setChildrenList(kids);

      // Validate or initialize active child
      if (kids.length > 0) {
        const stored = localStorage.getItem('parent_active_child_id');
        const exists = kids.some((k) => k._id === stored || k.child_id === stored);
        const activeId = exists && stored ? stored : kids[0]._id;
        setSelectedChildIdState(activeId);
        localStorage.setItem('parent_active_child_id', activeId);
      } else {
        setSelectedChildIdState(null);
      }
    } catch (err) {
      console.error('Failed to load parent children', err);
    } finally {
      if (!silent) setLoadingChildren(false);
    }
  }, [isParent]);

  useEffect(() => {
    if (isParent && user) {
      fetchChildren();
    } else {
      setChildrenList([]);
      setSelectedChildIdState(null);
    }
  }, [user?._id, isParent, fetchChildren]);

  // Keep ChildSwitcher badges and risk scores updated on live alerts
  useEffect(() => {
    if (!isParent) return;
    return subscribe((event) => {
      if (event.type === 'alert') {
        fetchChildren(true);
      }
    });
  }, [isParent, subscribe, fetchChildren]);

  const setSelectedChildId = (id: string) => {
    setSelectedChildIdState(id);
    localStorage.setItem('parent_active_child_id', id);
  };

  const linkChild = async (email: string) => {
    try {
      await api.post('/parent/link-child', { email });
      await fetchChildren();
      return { success: true };
    } catch (err: any) {
      const msg = err.response?.data?.detail || 'Failed to link child account';
      return { success: false, message: msg };
    }
  };

  const selectedChild =
    childrenList.find((k) => k._id === selectedChildId || k.child_id === selectedChildId) ||
    childrenList[0] ||
    null;

  return (
    <ParentChildContext.Provider
      value={{
        children: childrenList,
        selectedChildId,
        selectedChild,
        setSelectedChildId,
        loadingChildren,
        refreshChildren: fetchChildren,
        linkChild,
      }}
    >
      {children}
    </ParentChildContext.Provider>
  );
};

export const useParentChild = () => {
  const context = useContext(ParentChildContext);
  if (!context) {
    throw new Error('useParentChild must be used within a ParentChildProvider');
  }
  return context;
};
