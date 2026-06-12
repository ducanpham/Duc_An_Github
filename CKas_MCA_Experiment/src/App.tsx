import { BrowserRouter as Router, Routes, Route, Navigate, Link } from "react-router-dom"
import EngineerDashboard from "./pages/EngineerDashboard"
import AnalyticsDashboard from "./pages/AnalyticsDashboard"
import TesterInterface from "./pages/TesterInterface"
import UserGuide from "./pages/UserGuide"
import FilterAnalysis from "./pages/FilterAnalysis"

function App() {
  return (
    <Router>
      <div className="min-h-screen bg-background font-sans antialiased text-foreground">
        <nav className="border-b p-4 bg-card shadow-sm flex gap-4">
          <Link to="/engineer" className="font-semibold text-primary hover:underline">Engineer View</Link>
          <Link to="/engineer/analytics" className="font-semibold text-primary hover:underline">Analytics</Link>
          <Link to="/engineer/math" className="font-semibold text-primary hover:underline">Math Analysis</Link>
          <Link to="/tester" className="font-semibold text-primary hover:underline">Tester View</Link>
          <Link to="/guide" className="font-semibold text-primary hover:underline">Hướng dẫn (Guide)</Link>
        </nav>
        <main className="p-4 md:p-8">
          <Routes>
            <Route path="/" element={<Navigate to="/engineer" replace />} />
            <Route path="/engineer" element={<EngineerDashboard />} />
            <Route path="/engineer/analytics" element={<AnalyticsDashboard />} />
            <Route path="/engineer/math" element={<FilterAnalysis />} />
            <Route path="/tester" element={<TesterInterface />} />
            <Route path="/guide" element={<UserGuide />} />
          </Routes>
        </main>
      </div>
    </Router>
  )
}

export default App
