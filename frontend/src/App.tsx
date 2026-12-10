import { Link, Route, Routes } from "react-router-dom";
import FixPage from "./pages/FixPage";
import HomePage from "./pages/HomePage";
import LabelPage from "./pages/LabelPage";
import RatePage from "./pages/RatePage";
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
          <span className="flex gap-4 text-sm">
            <Link to="/label" className="underline">
              Label images
            </Link>
            <Link to="/rate" className="underline">
              Rate alt texts
            </Link>
          </span>
        </nav>
      </header>
      <main className="mx-auto max-w-4xl px-4 py-6">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/scan/:scanId" element={<ScanPage />} />
          <Route path="/scan/:scanId/fix" element={<FixPage />} />
          <Route path="/scan/:scanId/review" element={<ReviewPage />} />
          <Route path="/label" element={<LabelPage />} />
          <Route path="/rate" element={<RatePage />} />
        </Routes>
      </main>
    </div>
  );
}
