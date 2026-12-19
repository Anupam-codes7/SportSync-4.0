import { useEffect, useState } from 'react';

type Result<T> =
  | { state: 'loading' }
  | { state: 'ready'; value: T }
  | { state: 'error'; message: string };

export function useRequest<T>(key: string, load: (key: string, signal: AbortSignal) => Promise<T>) {
  const [request, setRequest] = useState({ key, revision: 0 });
  if (request.key !== key) setRequest({ key, revision: request.revision + 1 });
  const { revision } = request;
  const [snapshot, setSnapshot] = useState<{ key: string; revision: number; result: Result<T> }>();

  useEffect(() => {
    const controller = new AbortController();
    const commit = (result: Result<T>) => {
      if (!controller.signal.aborted) setSnapshot({ key, revision, result });
    };
    load(key, controller.signal).then(
      (value) => commit({ state: 'ready', value }),
      (error: unknown) => commit({ state: 'error', message: error instanceof PublicRequestError ? error.message : 'We couldn’t connect. Please try again.' }),
    );
    return () => controller.abort();
  }, [key, load, revision]);

  const result: Result<T> = snapshot?.key === key && snapshot.revision === revision ? snapshot.result : { state: 'loading' };
  function reload() {
    setRequest((current) => current === request ? { key, revision: revision + 1 } : current);
  }
  return {
    result,
    previous: snapshot?.result.state === 'ready' ? snapshot.result.value : undefined,
    reload,
    retry: () => {
      if (result.state === 'error') reload();
    },
  };
}

export class PublicRequestError extends Error {}
