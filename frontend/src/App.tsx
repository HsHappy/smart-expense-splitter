import React, { useState, useEffect } from 'react';
import { api, getStoredToken } from './api/client';
import { UserResponse } from './types/api';
import { AuthPage } from './pages/AuthPage';
import { GroupsPage } from './pages/GroupsPage';
import { GroupDetailPage } from './pages/GroupDetailPage';
import { Loader2 } from 'lucide-react';

export const App: React.FC = () => {
  const [currentUser, setCurrentUser] = useState<UserResponse | null>(null);
  const [selectedGroupId, setSelectedGroupId] = useState<number | null>(null);
  const [isInitializing, setIsInitializing] = useState(true);

  useEffect(() => {
    const initAuth = async () => {
      const token = getStoredToken();
      if (!token) {
        setIsInitializing(false);
        return;
      }

      try {
        const user = await api.auth.getMe();
        setCurrentUser(user);
      } catch {
        api.auth.logout();
        setCurrentUser(null);
      } finally {
        setIsInitializing(false);
      }
    };

    initAuth();
  }, []);

  const handleLogout = () => {
    api.auth.logout();
    setCurrentUser(null);
    setSelectedGroupId(null);
  };

  if (isInitializing) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-pine" aria-hidden="true" />
      </div>
    );
  }

  if (!currentUser) {
    return <AuthPage onAuthSuccess={(user) => setCurrentUser(user)} />;
  }

  if (selectedGroupId !== null) {
    return (
      <GroupDetailPage
        groupId={selectedGroupId}
        currentUser={currentUser}
        onBack={() => setSelectedGroupId(null)}
      />
    );
  }

  return (
    <GroupsPage
      currentUser={currentUser}
      onSelectGroup={(id) => setSelectedGroupId(id)}
      onLogout={handleLogout}
    />
  );
};

export default App;
