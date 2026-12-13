import { MotionConfig } from "framer-motion";
import { ChartColumn, ClipboardCheck, History, ScanSearch, Star, Tags } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import Logo from "./components/Logo";
import ThemeToggle from "./components/ThemeToggle";
import ToastProvider from "./components/Toasts";
import EvaluationPage from "./pages/EvaluationPage";
import FixPage from "./pages/FixPage";
import HistoryPage from "./pages/HistoryPage";
import HomePage from "./pages/HomePage";
import LabelPage from "./pages/LabelPage";
import RatePage from "./pages/RatePage";
import ReviewIndexPage from "./pages/ReviewIndexPage";
import ReviewPage from "./pages/ReviewPage";
import ScanPage from "./pages/ScanPage";

const NAV = [
  { to: "/", name: "Scan", icon: ScanSearch, current: (path: string) => path === "/" || /^\/scan\/\d+(\/fix)?$/.test(path) },
  { to: "/history", name: "History", icon: History, current: (path: string) => path === "/history" },
  { to: "/review", name: "Review", icon: ClipboardCheck, current: (path: string) => path.endsWith("/review") },
  { to: "/evaluation", name: "Evaluation", icon: ChartColumn, current: (path: string) => path === "/evaluation" },
  { to: "/label", name: "Label", icon: Tags, current: (path: string) => path === "/label" },
  { to: "/rate", name: "Rate", icon: Star, current: (path: string) => path === "/rate" },
];

export default function App() {
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const previous = useRef(pathname);

  // A screen reader or keyboard user starts at the top of the new page, not where the
  // link was.
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    main.current?.focus();
  }, [pathname]);

  return (
    <MotionConfig reducedMotion="user">
      <ToastProvider>
        <div className="flex min-h-screen flex-col">
          <a
            href="#main"
            className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-10 focus:rounded-xl focus:bg-card focus:px-4 focus:py-2 focus:font-semibold focus:shadow-card"
          >
            Skip to content
          </a>
          <header className="border-b border-line bg-card">
            <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
              <Link to="/" className="flex items-center gap-2 rounded-lg text-base font-bold tracking-tight">
                <Logo />
                A11y Fix Agent
              </Link>
              <div className="order-2 lg:order-3">
                <ThemeToggle />
              </div>
              <nav aria-label="Main" className="order-3 w-full lg:order-2 lg:ml-auto lg:w-auto">
                <ul className="-mx-1 flex flex-wrap gap-1 text-sm font-medium">
                  {NAV.map(({ to, name, icon: Icon, current }) => (
                    <li key={to}>
                      <Link
                        to={to}
                        aria-current={current(pathname) ? "page" : undefined}
                        className="flex items-center gap-1.5 rounded-xl px-3 py-2 text-muted transition-colors hover:bg-subtle hover:text-ink aria-[current=page]:bg-primary-soft aria-[current=page]:font-semibold aria-[current=page]:text-accent-text"
                      >
                        <Icon aria-hidden="true" className="size-4" />
                        {name}
                      </Link>
                    </li>
                  ))}
                </ul>
              </nav>
            </div>
          </header>
          <main id="main" ref={main} tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/history" element={<HistoryPage />} />
              <Route path="/review" element={<ReviewIndexPage />} />
              <Route path="/evaluation" element={<EvaluationPage />} />
              <Route path="/scan/:scanId" element={<ScanPage />} />
              <Route path="/scan/:scanId/fix" element={<FixPage />} />
              <Route path="/scan/:scanId/review" element={<ReviewPage />} />
              <Route path="/label" element={<LabelPage />} />
              <Route path="/rate" element={<RatePage />} />
            </Routes>
          </main>
          <footer className="border-t border-line bg-card">
            <p className="mx-auto max-w-6xl px-4 py-4 text-xs text-muted">
              Automated checks find only some accessibility problems. A clean result does not mean a page conforms to WCAG.
            </p>
          </footer>
        </div>
      </ToastProvider>
    </MotionConfig>
  );
}
