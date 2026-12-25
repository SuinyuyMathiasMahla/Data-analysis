import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "StatLab — Research data analysis",
  description: "Clean, analyse and report your research data with deterministic statistics.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
