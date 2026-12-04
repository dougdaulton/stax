import type { Metadata, Viewport } from "next";
// import { InstallPrompt } from "@/components/install-prompt";
import "./globals.css";

export const metadata: Metadata = {
  title: "Stax",
  description: "Household work, assigned, tracked, and paid.",
  applicationName: "Stax",
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: "Stax",
  },
  icons: {
    icon: [
      { url: "/icons/favicon-32.png", sizes: "32x32", type: "image/png" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: "/icons/apple-touch-icon.png",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#1668e3",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        {children}
        {/* Install (Add to Home Screen) prompt — disabled for now. */}
        {/* <InstallPrompt /> */}
      </body>
    </html>
  );
}
