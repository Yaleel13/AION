import { headers } from "next/headers"
import { AionShell } from "@/components/aion-shell"
import { isLocalDesktopRequest } from "@/lib/aion/owner-session"

export default async function Page() {
  return <AionShell desktop={isLocalDesktopRequest(await headers())} />
}
