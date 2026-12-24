import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "人因工程科研工作台 · Human Factors Research Workbench",
  description: "冷静克制、可审计、受人工门控管理的人因工程研究编排与证据治理工作台。",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
