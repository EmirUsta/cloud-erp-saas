import type { ReactNode } from 'react';

export function AltEylemCubugu({ children }: { children: ReactNode }) {
  return (
    <div className="fixed inset-x-0 bottom-[calc(5.5rem_+_env(safe-area-inset-bottom))] z-30 border-t border-kenar bg-yuzey/95 px-4 py-3 shadow-lg backdrop-blur lg:static lg:mt-6 lg:flex lg:justify-end lg:border-0 lg:bg-transparent lg:p-0 lg:shadow-none">
      {children}
    </div>
  );
}
