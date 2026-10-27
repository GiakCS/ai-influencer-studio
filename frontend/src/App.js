import { useEffect } from 'react';
import './App.css';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import PinLock from './pages/PinLock';
import Roster from './pages/Roster';
import CreateCharacter from './pages/CreateCharacter';
import CharacterDetail from './pages/CharacterDetail';
import { Toaster } from './components/ui/sonner';

const Gate = () => {
  const { unlocked } = useAuth();
  if (!unlocked) return <PinLock />;
  return (
    <Routes>
      <Route path="/" element={<Roster />} />
      <Route path="/create" element={<CreateCharacter />} />
      <Route path="/character/:id" element={<CharacterDetail />} />
    </Routes>
  );
};

function App() {
  useEffect(() => { document.title = 'Influencer Studio'; }, []);
  return (
    <div className="App">
      <AuthProvider>
        <BrowserRouter>
          <Gate />
        </BrowserRouter>
        <Toaster position="top-center" theme="dark" richColors />
      </AuthProvider>
    </div>
  );
}

export default App;
