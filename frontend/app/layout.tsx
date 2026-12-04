import type { Metadata, Viewport } from "next";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
// import { InstallPrompt } from "@/components/install-prompt";
import "./globals.css";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("stax.app");
  return {
    title: t("name"),
    description: t("description"),
    applicationName: t("name"),
    appleWebApp: {
      capable: true,
      statusBarStyle: "default",
      title: t("name"),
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
}

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#1668e3",
};

export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  // The page's language (WCAG 3.1.1): the user's choice, else the browser's.
  const locale = await getLocale();
  return (
    <html lang={locale}>
      <body>
        <NextIntlClientProvider>{children}</NextIntlClientProvider>
        {/* Install (Add to Home Screen) prompt — disabled for now. */}
        {/* <InstallPrompt /> */}
      </body>
    </html>
  );
}
