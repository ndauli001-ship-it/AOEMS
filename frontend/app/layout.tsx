import "./globals.css";
import { StackTables } from "./stack";
export const metadata = { title: "AOEMS" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" /></head><body>{children}<StackTables /></body></html>;
}
