import { useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "./components/layout/ThemeProvider";
import { AppShell } from "./components/layout/AppShell";
import { HomePage } from "./features/home/HomePage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { EvidenceReviewPage } from "./features/annotation/EvidenceReviewPage";
import { ExperimentsPage } from "./features/experiments/ExperimentsPage";
import { ModelsPage } from "./features/models/ModelsPage";
import { DatasetsPage } from "./features/datasets/DatasetsPage";
import { MemoryPage } from "./features/research/MemoryPage";
import { KnowledgeGraphPage } from "./features/knowledge/KnowledgeGraphPage";
import { SettingsPage } from "./features/settings/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

export default function App() {
  const [focusMode, setFocusMode] = useState(false);

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <BrowserRouter>
          <AppShell focusMode={focusMode}>
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/research" element={<MemoryPage />} />
              <Route path="/experiments" element={<ExperimentsPage />} />
              <Route path="/models" element={<ModelsPage />} />
              <Route
                path="/annotation"
                element={<EvidenceReviewPage focusMode={focusMode} setFocusMode={setFocusMode} />}
              />
              <Route path="/datasets" element={<DatasetsPage />} />
              <Route path="/graph" element={<KnowledgeGraphPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </AppShell>
        </BrowserRouter>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
