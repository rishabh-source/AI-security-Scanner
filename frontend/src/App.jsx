import { Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import Onboarding from './pages/Onboarding';
import ResourceDetail from './pages/ResourceDetail';

function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/onboard" element={<Onboarding />} />
        <Route path="/resources/:id" element={<ResourceDetail />} />
      </Routes>
    </Layout>
  );
}

export default App;
