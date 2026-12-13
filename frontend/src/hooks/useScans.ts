import { useEffect, useState } from "react";
import { getScans, type ScanListItem } from "../api";

export function useScans() {
  const [scans, setScans] = useState<ScanListItem[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    getScans().then(setScans, (failure: Error) => setError(failure.message));
  }, []);
  return { scans, error };
}
