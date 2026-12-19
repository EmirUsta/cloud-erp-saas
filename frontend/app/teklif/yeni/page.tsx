'use client';

import { useRouter } from 'next/navigation';
import { ArrowLeft } from 'lucide-react';
import { Alert, Button, PageHeader } from '@/components/ui';
import { useTenantView } from '@/lib/tenantView';
import { TeklifFormu } from '../TeklifFormu';

export default function YeniTeklifPage() {
  const router = useRouter();
  const tenantView = useTenantView();

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        baslik="Yeni Teklif"
        aciklama="Taslak olarak kaydedin, hazır olduğunda müşterinize gönderin."
        geri={
          <Button variant="hayalet" boyut="sm" ikon={ArrowLeft} onClick={() => router.push('/teklif')}>
            Tekliflere dön
          </Button>
        }
      />
      {tenantView ? (
        <Alert tonu="bilgi">Salt okunur görünümde yeni teklif oluşturulamaz.</Alert>
      ) : (
        <TeklifFormu />
      )}
    </div>
  );
}
