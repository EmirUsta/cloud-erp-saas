import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import TenantViewBanner from "@/components/TenantViewBanner";
import SwKayit from "@/components/SwKayit";
import AppShell from "@/components/AppShell";
import { ToastSaglayici } from "@/components/ui/Toast";
import { MARKA } from "@/lib/marka";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: MARKA.ad,
  description: "Entegre Ticari Set Yönetim Sistemi",
  applicationName: MARKA.ad,
  icons: {
    apple: "/apple-touch-icon.png",
  },
  appleWebApp: {
    capable: true,
    title: MARKA.ad,
    statusBarStyle: "default",
  },
};

export const viewport: Viewport = {
  themeColor: "#1d4ed8",
  viewportFit: "cover",
};

export const instant = false;

export default async function RootLayout({ children }: LayoutProps<"/">) {
  await connection();
  return (
    <html
      lang="tr"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <SwKayit />
        <TenantViewBanner />
        <ToastSaglayici>
          <AppShell>{children}</AppShell>
        </ToastSaglayici>
      </body>
    </html>
  );
}
