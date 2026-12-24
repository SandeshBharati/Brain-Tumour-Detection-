import { useCallback, useEffect, useState } from "react";
import api, { errorMessage } from "./api/client";

/** GET a URL with loading/error state; `reload()` fetches again. Pass null to skip. */
export function useApi(url, params) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(Boolean(url));
  const key = JSON.stringify(params || {});

  const reload = useCallback(async () => {
    if (!url) return;
    setLoading(true); setError("");
    try {
      const res = await api.get(url, { params: JSON.parse(key) });
      setData(res.data);
    } catch (err) {
      setError(err?.response?.status === 404 ? "Not found, or you do not have access." : errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [url, key]);

  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setData };
}
