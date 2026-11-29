import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "Racksmith | Storage Rack Designer",
  description: "Design a wooden storage rack around your totes, shelves, workbench, and available space.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
