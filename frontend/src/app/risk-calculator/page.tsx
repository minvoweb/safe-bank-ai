import type { Metadata } from "next";
import Calculator from "./Calculator";

export const metadata: Metadata = { title: "SAFE Risk Calculator – SAFE BANK AI" };

export default function Page() {
  return <Calculator />;
}
