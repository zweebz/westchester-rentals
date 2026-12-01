import type { Metadata, Viewport } from "next";
import { AuthGate } from "@/components/AuthGate";
import "./globals.css";

export const metadata: Metadata = {
  title: "Westchester Rentals | Zachary & Ima 2BR Apartment Tracker",
  description:
    "Luxury 2-bedroom apartment tracker and web-scraping registry across Westchester County for an April 15–30, 2027 move-in window.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#090d16",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">
        <AuthGate>{children}</AuthGate>
      </body>
    </html>
  );
}

