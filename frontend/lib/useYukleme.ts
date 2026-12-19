import { useCallback, useEffect, useState } from 'react';

export function useYukleme(yukle: () => void | Promise<void>): () => void {
  const [tetik, setTetik] = useState(0);
  useEffect(() => {
    void yukle();
  }, [yukle, tetik]);
  return useCallback(() => setTetik((t) => t + 1), []);
}

export function useIlkYukleme(yukle: () => void | Promise<void>): void {
  const [sabit] = useState(() => yukle);
  useEffect(() => {
    void sabit();
  }, [sabit]);
}
