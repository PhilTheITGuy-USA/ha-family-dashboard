import { act, cleanup, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { useWhoami } from "./useWhoami";

const ADA = { user: { id: "abc123", username: "ada", display_name: "Ada" }, version: "0.0.1" };

const fetchMock = vi.fn<typeof fetch>();
const good = () => Response.json(ADA);
const unauthorized = () => new Response("401: Unauthorized", { status: 401 });

/** Let time pass, including the promises that settle on the way. */
const pass = (seconds: number) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000));

/** What the browser does when the person returns to the app. */
const becomeVisible = () => act(async () => void document.dispatchEvent(new Event("visibilitychange")));

/** A request that never answers, as after the device slept, but that can be aborted. */
const hang: typeof fetch = (_url, init) =>
  new Promise((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => reject(new DOMException("", "AbortError")));
  });

beforeEach(() => {
  vi.useFakeTimers();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

test("requests a relative URL", async () => {
  fetchMock.mockImplementation(async () => good());
  renderHook(() => useWhoami());
  await pass(0);
  expect(fetchMock.mock.calls[0][0]).toBe("api/whoami");
});

test.each([
  ["a 401", unauthorized],
  ["a 502", () => new Response("Bad Gateway", { status: 502 })],
  ["an HTML page with status 200", () => new Response("<html></html>")],
  ["JSON of the wrong shape", () => Response.json({ message: "hello" })],
])("keeps the user and reconnects after %s", async (_name, bad) => {
  fetchMock.mockImplementationOnce(async () => good()).mockImplementationOnce(async () => bad());
  fetchMock.mockImplementation(async () => good());
  const { result } = renderHook(() => useWhoami());
  await pass(0);
  expect(result.current).toMatchObject({ status: "ok", user: { display_name: "Ada" } });

  await pass(15);
  expect(result.current).toMatchObject({ status: "reconnecting", user: { display_name: "Ada" } });

  await pass(3);
  expect(result.current).toMatchObject({ status: "ok", user: { display_name: "Ada" } });
});

test("gives up on a hung request after 10 seconds and retries", async () => {
  fetchMock.mockImplementationOnce(hang);
  fetchMock.mockImplementation(async () => good());
  const { result } = renderHook(() => useWhoami());
  await pass(9);
  expect(fetchMock).toHaveBeenCalledTimes(1);
  await pass(1);
  expect(result.current.status).toBe("reconnecting");
  await pass(3);
  expect(result.current.status).toBe("ok");
});

test("checks at once when the page becomes visible, even with a request hanging", async () => {
  fetchMock.mockImplementationOnce(async () => good()).mockImplementationOnce(hang);
  fetchMock.mockImplementationOnce(async () => unauthorized());
  fetchMock.mockImplementation(async () => good());
  const { result } = renderHook(() => useWhoami());
  await pass(0);
  expect(result.current.lastGapSeconds).toBeNull();
  await pass(15); // the request that hangs

  await becomeVisible();
  expect(fetchMock).toHaveBeenCalledTimes(3);
  expect(result.current.status).toBe("reconnecting");

  await pass(3);
  expect(result.current).toMatchObject({ status: "ok", lastGapSeconds: 3 });
});

test("stops asking when the page is closed", async () => {
  fetchMock.mockImplementation(async () => good());
  const { unmount } = renderHook(() => useWhoami());
  await pass(0);
  unmount();
  await pass(60);
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

test("App never shows a sign-in form", async () => {
  fetchMock.mockImplementationOnce(async () => good());
  fetchMock.mockImplementation(async () => unauthorized());
  const { container } = render(<App />);
  await pass(15);
  expect(screen.getByRole("status").textContent).toContain("Reconnecting");
  expect(screen.getByText("Ada")).toBeTruthy();
  expect(container.querySelector("input, form")).toBeNull();
});

test("App explains a missing user", async () => {
  fetchMock.mockImplementation(async () => Response.json({ user: null, version: "0.0.1" }));
  render(<App />);
  await pass(0);
  expect(screen.getByText("Home Assistant did not say who is signed in.")).toBeTruthy();
});
