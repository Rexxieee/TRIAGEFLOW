import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { OpsProvider } from "@/components/OpsContext";
import { OpsShell } from "@/components/OpsShell";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "TriageFlow — AI IT & SaaS Ticket Triage Ops Console",
  description:
    "AI-powered IT & SaaS workflow automation, RAG knowledge base, deterministic policy guardrails, and human-in-the-loop ticket triage dashboard.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} dark h-full antialiased`}
    >
      <body className="min-h-full bg-[#09090b] text-zinc-100 selection:bg-emerald-500/30 selection:text-emerald-100">
        <OpsProvider>
          <OpsShell>{children}</OpsShell>
        </OpsProvider>
      </body>
    </html>
  );
}
