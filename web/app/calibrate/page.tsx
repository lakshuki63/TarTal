import type { Metadata } from "next";
import { Calibrate } from "@/components/Calibrate";

export const metadata: Metadata = { title: "Measure my hand" };

export default function CalibratePage() {
  return <Calibrate />;
}
