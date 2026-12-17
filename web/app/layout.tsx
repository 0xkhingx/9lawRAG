import type { Metadata } from "next";
import { Public_Sans, Spectral } from "next/font/google";
import "./globals.css";

const ui = Public_Sans({ subsets: ["latin"], weight: ["400", "700"], variable: "--font-ui" });
const law = Spectral({ subsets: ["latin"], weight: ["400", "600"], style: ["normal", "italic"], variable: "--font-law" });

export const metadata: Metadata = {
  title: "Ask the law: Nigerian legislation, cited",
  description: "Answers from the text of Nigerian legislation, each linked to the section it comes from. Legal information, not legal advice.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${ui.variable} ${law.variable}`}>
      <body>{children}</body>
    </html>
  );
}
