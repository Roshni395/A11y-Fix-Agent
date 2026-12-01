import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { startScan } from "../api";
import ErrorMessage from "../components/ErrorMessage";

export default function HomePage() {
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const scan = await startScan(url.trim());
      navigate(`/scan/${scan.scan_id}`);
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-2xl font-semibold">Scan a page</h1>
      <label className="block text-sm font-medium" htmlFor="url">
        Page URL
      </label>
      <div className="flex gap-2">
        <input
          id="url"
          type="text"
          required
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="https://example.com"
          className="flex-1 rounded border border-slate-300 px-3 py-2"
        />
        <button
          type="submit"
          disabled={busy || !url.trim()}
          className="rounded bg-blue-700 px-4 py-2 text-white disabled:opacity-50"
        >
          {busy ? "Scanning…" : "Start scan"}
        </button>
      </div>
      {busy && <p className="text-sm text-slate-600">Loading the page and running axe. This can take up to a minute.</p>}
      {error && <ErrorMessage message={error} />}
    </form>
  );
}
