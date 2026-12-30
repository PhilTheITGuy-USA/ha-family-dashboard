import { useEffect, useState } from "react";

export type User = { id: string; username: string | null; display_name: string | null };

export type Whoami = {
  user: User | null;
  /** False until the server has answered once. */
  loaded: boolean;
  status: "ok" | "reconnecting";
  /** Seconds from returning to the page until the server answered again. */
  lastGapSeconds: number | null;
  version: string | null;
};

type Answer = Pick<Whoami, "user" | "version">;

const POLL_MS = 15_000;
const RETRY_MS = 3_000;
const TIMEOUT_MS = 10_000;

async function askServer(signal: AbortSignal): Promise<Answer> {
  // Relative on purpose: under Ingress the app does not live at "/".
  const response = await fetch("api/whoami", { signal, cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  // Throws on an HTML error page that arrives with status 200.
  const answer = await response.json();
  if (answer?.user === undefined) throw new Error("Unexpected answer");
  return answer;
}

/**
 * Asks the server who is signed in, and keeps asking.
 *
 * After a device sleeps, Home Assistant needs a moment to renew the Ingress session, and until
 * then requests get a 401, hang or fail. All of that means "reconnecting": the last known user
 * stays, and this keeps trying. It is never a reason to ask anyone to sign in.
 */
export function useWhoami(): Whoami {
  const [state, setState] = useState<Whoami>({
    user: null,
    loaded: false,
    status: "ok",
    lastGapSeconds: null,
    version: null,
  });

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    let current: AbortController | undefined;
    let returnedAt: number | null = null;

    async function check() {
      // Only one request at a time. One left over from before the sleep may hang, so drop it.
      clearTimeout(timer);
      current?.abort();
      const request = new AbortController();
      current = request;
      const timeout = setTimeout(() => request.abort(), TIMEOUT_MS);

      let answer: Answer | null = null;
      try {
        answer = await askServer(request.signal);
      } catch {
        // Every failure is handled the same way, below.
      }
      clearTimeout(timeout);
      // A newer check has taken over, or the page has closed.
      if (current !== request) return;

      if (answer) {
        const { user, version } = answer;
        const gap = returnedAt === null ? null : Math.round((Date.now() - returnedAt) / 1000);
        returnedAt = null;
        setState((old) => ({
          user,
          version,
          loaded: true,
          status: "ok",
          lastGapSeconds: gap ?? old.lastGapSeconds,
        }));
      } else {
        setState((old) => ({ ...old, status: "reconnecting" }));
      }
      timer = setTimeout(check, answer ? POLL_MS : RETRY_MS);
    }

    function returned() {
      returnedAt ??= Date.now();
      void check();
    }
    function onVisibility() {
      if (document.visibilityState === "visible") returned();
    }
    // `persisted` means the browser brought back a frozen page; a first load has it false.
    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) returned();
    }

    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("pageshow", onPageShow);
    window.addEventListener("online", check);
    void check();

    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pageshow", onPageShow);
      window.removeEventListener("online", check);
      clearTimeout(timer);
      current?.abort();
      current = undefined;
    };
  }, []);

  return state;
}
