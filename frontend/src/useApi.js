import { useCallback, useEffect, useRef, useState } from "react";
import api, { errorMessage } from "./api/client";

/** GET a URL with loading/error state; `reload()` fetches again. Pass null to skip. */
export function useApi(url, params) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(Boolean(url));
  const key = JSON.stringify(params || {});
  const latest = useRef(0); // only the newest request may update the state

  const reload = useCallback(async () => {
    if (!url) return;
    const request = ++latest.current;
    setLoading(true); setError("");
    try {
      const res = await api.get(url, { params: JSON.parse(key) });
      if (request === latest.current) setData(res.data);
    } catch (err) {
      if (request === latest.current) setError(err?.response?.status === 404 ? "Not found, or you do not have access." : errorMessage(err));
    } finally {
      if (request === latest.current) setLoading(false);
    }
  }, [url, key]);

  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setData };
}
