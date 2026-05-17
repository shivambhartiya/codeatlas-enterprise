import { BrowserRouter, Route, Routes } from 'react-router-dom';
import LandingPage from './pages/LandingPage';
import IngestionPage from './pages/IngestionPage';
import DashboardPage from './pages/DashboardPage';
import ArchitecturePage from './pages/ArchitecturePage';
import WorkflowPage from './pages/WorkflowPage';
import AssistantPage from './pages/AssistantPage';
import ImpactPage from './pages/ImpactPage';
import DocumentationPage from './pages/DocumentationPage';

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-atlas-ink text-atlas-text">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/ingest" element={<IngestionPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/architecture" element={<ArchitecturePage />} />
          <Route path="/workflow" element={<WorkflowPage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/impact" element={<ImpactPage />} />
          <Route path="/documentation" element={<DocumentationPage />} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}
