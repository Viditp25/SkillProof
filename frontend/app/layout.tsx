import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { Navbar } from "@/components/Navbar";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
});

export const metadata: Metadata = {
  title: "SkillProof — Repository-Aware Code Defense",
  description:
    "We plant a bug in your code. Can you find it? AST-cited code-defense practice and mentor-assisted review by Team ShunyaTech (Build Setu 2026).",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`${inter.variable} ${jetbrainsMono.variable}`} suppressHydrationWarning>
      <body className="min-h-screen bg-[#FAFAFA] font-sans text-[#09090B] antialiased">
        <Navbar />
        {children}
      </body>
    </html>
  );
}
