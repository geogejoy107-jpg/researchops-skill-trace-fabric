import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { headers } from "next/headers";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export async function generateMetadata(): Promise<Metadata> {
  const requestHeaders = await headers();
  const host = requestHeaders.get("x-forwarded-host") ?? requestHeaders.get("host") ?? "localhost:3000";
  const protocol = requestHeaders.get("x-forwarded-proto") ?? (host.startsWith("localhost") ? "http" : "https");
  const origin = `${protocol}://${host}`;

  return {
    metadataBase: new URL(origin),
    title: "ResearchOps Skill & Trace Fabric · GOAI M1",
    description: "An interactive, evidence-first demo of five bounded research agents, seven versioned Skills and deterministic TraceBundle replay.",
    openGraph: {
      title: "ResearchOps Skill & Trace Fabric",
      description: "Make multi-agent research execution governable, reviewable and replayable.",
      type: "website",
      images: [{ url: `${origin}/og.png`, width: 1731, height: 909, alt: "ResearchOps Skill & Trace Fabric" }],
    },
    twitter: {
      card: "summary_large_image",
      title: "ResearchOps Skill & Trace Fabric",
      description: "Governable · Reviewable · Replayable",
      images: [`${origin}/og.png`],
    },
  };
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${geistSans.variable} ${geistMono.variable}`}>{children}</body>
    </html>
  );
}
