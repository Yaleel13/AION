import { headers } from "next/headers"
import { AionShell } from "@/components/aion-shell"
import { isLocalDesktopRequest } from "@/lib/aion/owner-session"
import { OwnerDashboard } from "@/components/owner/owner-dashboard"

export const metadata = {
  title: "AION Owner Dashboard — Phase 2",
  description: "Approvals, leads, paper trading, and risk controls",
}

export default async function OwnerPage() {
  if (isLocalDesktopRequest(await headers())) return <AionShell desktop initialMode="boardroom" />
  return <OwnerDashboard />
}
