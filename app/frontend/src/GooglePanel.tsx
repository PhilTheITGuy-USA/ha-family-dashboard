import { type FormEvent, useEffect, useState } from "react";

type Status = { configured: boolean; connected: boolean };

const RETRY_MS = 3_000;
// Longer than the server may wait for Google.
const TIMEOUT_MS = 30_000;

/** A problem the server explained in words meant for the person. */
class Explained extends Error {}

/** Relative addresses on purpose: under Ingress the app does not live at "/". */
async function ask<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...options,
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  // Throws on an HTML page or Home Assistant's own 401 text.
  const answer = await response.json();
  if (response.status === 400 && answer.message) throw new Explained(answer.message);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return answer;
}

const post = <T,>(path: string, body?: object) =>
  ask<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });

async function askStatus(): Promise<Status> {
  const status = await ask<Status>("api/google/status");
  if (typeof status?.connected !== "boolean") throw new Error("Unexpected answer");
  return status;
}

/** Connects a Google account by pasting an address; `google.py` explains why. */
export function GooglePanel() {
  const [status, setStatus] = useState<Status | null>(null);
  const [signInUrl, setSignInUrl] = useState<string | null>(null);
  const [pasted, setPasted] = useState("");
  const [calendars, setCalendars] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Keep asking until the server answers once. App shows "Reconnecting" meanwhile.
  useEffect(() => {
    let closed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const answer = await askStatus();
        if (!closed) setStatus(answer);
      } catch {
        if (!closed) timer = setTimeout(load, RETRY_MS);
      }
    }
    void load();
    return () => {
      closed = true;
      clearTimeout(timer);
    };
  }, []);

  /** Run one action at a time and show what went wrong. The pasted address stays. */
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (problem) {
      setError(
        problem instanceof Explained
          ? problem.message
          : "The connection was interrupted. Try again.",
      );
    }
    setBusy(false);
  }

  async function start() {
    setSignInUrl((await post<{ url: string }>("api/google/start")).url);
    setPasted("");
  }

  async function finish() {
    await post("api/google/finish", { url: pasted });
    // The address is used up now, whatever happens to the count.
    setSignInUrl(null);
    setStatus({ configured: true, connected: true });
    await check();
  }

  async function check() {
    setCalendars(null);
    try {
      setCalendars((await ask<{ calendars: number }>("api/google/check")).calendars);
    } catch (problem) {
      // The check may have found that Google ended the access.
      if (problem instanceof Explained) setStatus(await askStatus());
      throw problem;
    }
  }

  if (!status) return null;
  return (
    <section className="mt-6 border-t border-background pt-4">
      <h2 className="font-bold">Google Calendar</h2>
      {!status.configured ? (
        <p className="mt-2 text-sm">Add the Google client in the app's configuration.</p>
      ) : (
        <>
          {status.connected && (
            <p className="mt-2 text-sm font-semibold">
              Connected.
              {calendars !== null &&
                ` ${calendars} ${calendars === 1 ? "calendar" : "calendars"} found.`}
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {status.connected && (
              <Button disabled={busy} onClick={() => run(check)}>
                Check calendars
              </Button>
            )}
            <Button disabled={busy} onClick={() => run(start)}>
              {status.connected ? "Connect again" : "Connect Google"}
            </Button>
          </div>
          {signInUrl && (
            <form
              className="mt-4 grid gap-3 text-sm"
              onSubmit={(event: FormEvent) => {
                event.preventDefault();
                void run(finish);
              }}
            >
              <a
                href={signInUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="py-2 font-bold text-primary underline"
              >
                Open the Google sign-in page
              </a>
              <p id="google-help">
                After you allow access, the page will not load. That is expected. Copy its full
                address and paste it here.
              </p>
              <input
                type="text"
                aria-label="Address from the Google page"
                aria-describedby="google-help"
                autoComplete="off"
                autoCapitalize="off"
                spellCheck={false}
                value={pasted}
                onChange={(event) => setPasted(event.target.value)}
                className="w-full rounded-lg border border-muted p-3 text-base"
              />
              <Button type="submit" disabled={busy || !pasted.trim()}>
                Finish
              </Button>
            </form>
          )}
        </>
      )}
      {error && (
        <p role="alert" className="mt-3 text-sm font-semibold text-red-700">
          {error}
        </p>
      )}
    </section>
  );
}

function Button(props: React.ComponentProps<"button">) {
  return (
    <button
      type="button"
      {...props}
      className="min-h-11 rounded-lg bg-foreground px-4 font-bold text-white disabled:opacity-50"
    />
  );
}
