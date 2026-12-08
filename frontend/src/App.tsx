import { Link, Route, Routes } from "react-router-dom";
import FixPage from "./pages/FixPage";
import HomePage from "./pages/HomePage";
import LabelPage from "./pages/LabelPage";
import ReviewPage from "./pages/ReviewPage";
import ScanPage from "./pages/ScanPage";

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <nav className="mx-auto flex max-w-4xl items-baseline justify-between px-4 py-3">
          <Link to="/" className="font-semibold">
            A11y Fix Agent
          </Link>
          <Link to="/label" className="text-sm underline">
            Label images
          </Link>
        </nav>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/scan/:scanId" element={<ScanPage />} />
          <Route path="/scan/:scanId/fix" element={<FixPage />} />
          <Route path="/scan/:scanId/review" element={<ReviewPage />} />
          <Route path="/label" element={<LabelPage />} />
        </Routes>
      </main>
    </div>
  );
}
