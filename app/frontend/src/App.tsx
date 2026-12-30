import { GooglePanel } from "./GooglePanel";
import { useWhoami, type Whoami } from "./useWhoami";

/** The proof-of-concept page: who is signed in, and whether the connection holds. */
export function App() {
  const whoami = useWhoami();
  const online = whoami.status === "ok" && whoami.loaded;

  return (
    <main className="flex min-h-dvh items-center justify-center bg-background p-4 text-foreground">
      <section className="w-full max-w-md rounded-2xl bg-white p-6 shadow-sm">
        <h1 className="text-xl font-extrabold">Family</h1>
        <div className="mt-4 break-words">
          <SignedIn {...whoami} />
        </div>
        <p role="status" className="mt-4 flex items-center gap-2 text-sm font-semibold">
          <span
            aria-hidden
            className={`size-2.5 rounded-full ${online ? "bg-green-600" : "bg-amber-500"}`}
          />
          {statusText(whoami)}
        </p>
        {whoami.lastGapSeconds !== null && (
          <p className="mt-1 text-sm text-muted">
            Last return: reconnected in {whoami.lastGapSeconds} s
          </p>
        )}
        {whoami.user && <GooglePanel />}
        {whoami.version && <p className="mt-4 text-xs text-muted">Version {whoami.version}</p>}
      </section>
    </main>
  );
}

function SignedIn({ user, loaded }: Whoami) {
  if (!loaded) return null;
  if (!user) return <p>Home Assistant did not say who is signed in.</p>;
  return (
    <>
      <p className="text-sm text-muted">Signed in as</p>
      <p className="text-2xl font-bold text-primary">
        {user.display_name ?? user.username ?? user.id}
      </p>
    </>
  );
}

function statusText({ status, loaded }: Whoami): string {
  if (status === "reconnecting") return "Reconnecting…";
  return loaded ? "Connected" : "Connecting…";
}
