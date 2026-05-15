import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Naive Query Discovery Engine",
  description: "Growth query discovery dashboard",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
