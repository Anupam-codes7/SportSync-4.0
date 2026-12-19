import { useCallback } from 'react';
import { useRequest } from '../catalogue/useRequest';
import { useIdentity } from '../identity/Session';
import { ReservationError, sessionIssues } from './api';

export function usePrivateRead<T>(key: string, load: (key: string, signal: AbortSignal) => Promise<T>) {
  const { refresh } = useIdentity();
  const read = useCallback(async (key: string, signal: AbortSignal) => {
    try {
      return await load(key, signal);
    } catch (error) {
      if (!signal.aborted && error instanceof ReservationError && sessionIssues.includes(error.code)) void refresh();
      throw error;
    }
  }, [load, refresh]);
  return useRequest(key, read);
}
