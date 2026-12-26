import { useCallback, useEffect, useRef, useState } from "react";

/** Loads data when deps change; exposes {data, error, loading, reload}. Ignores stale responses. */
export default function useAsync(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const id = useRef(0);
  const run = useCallback(() => {
    const my = ++id.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    return Promise.resolve().then(fn).then(
      (data) => { if (my === id.current) setState({ data, error: null, loading: false }); return data; },
      (error) => { if (my === id.current) setState({ data: null, error, loading: false }); },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { run(); }, [run]);
  return { ...state, reload: run };
}
