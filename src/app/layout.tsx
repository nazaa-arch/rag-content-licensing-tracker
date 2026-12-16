import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RAG Content Licensing & Attribution Tracker",
  description:
    "Track journalistic content licenses, inline citations, TDM opt-outs, and publisher royalties across RAG pipelines.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
