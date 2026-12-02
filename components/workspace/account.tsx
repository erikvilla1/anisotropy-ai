"use client";

import { useEffect, useState } from "react";
import { browserStorage } from "@/components/studio/project-context";
import { noteAccount } from "@/lib/project-store";
import { signedIn, type SignedIn } from "@/lib/studio-api";

/** Who is signed in (ADR-0159), as the API says once it answers; null until then, or when it does not say. */
export function useSignedIn(apiBaseUrl: string): SignedIn | null {
  const [who, setWho] = useState<SignedIn | null>(null);
  useEffect(() => {
    let current = true;
    void signedIn(apiBaseUrl).then((answer) => { if (current) setWho(answer); });
    return () => { current = false; };
  }, [apiBaseUrl]);
  return who;
}

/** Keeps each account's projects apart in this browser (ADR-0159): on every workspace page, the account the API names is noted, and when
 * it is not the one this browser last signed in as (someone else signed in here) the page is loaded again, so it is drawn from the
 * signed-in account's own list, never the last person's. With no answer nothing changes. Renders nothing. */
export function AccountKeeper({ apiBaseUrl }: { apiBaseUrl: string }) {
  const who = useSignedIn(apiBaseUrl);
  useEffect(() => {
    if (who && noteAccount(browserStorage(), who.email)) window.location.reload();
  }, [who]);
  return null;
}
