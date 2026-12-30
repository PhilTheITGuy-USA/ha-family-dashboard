import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { GooglePanel } from "./GooglePanel";

const HELP =
  "After you allow access, the page will not load. That is expected. Copy its full address and paste it here.";
const PASTED = "http://127.0.0.1:8765/?state=s&code=c";

const answers: Record<string, () => Response | Promise<Response>> = {};
const fetchMock = vi.fn<typeof fetch>(async (url) => answers[String(url)]());

const settle = (seconds = 0) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000));
const status = (configured: boolean, connected: boolean) => () =>
  Response.json({ configured, connected });
const refuse = (message: string) => () => Response.json({ message }, { status: 400 });

async function tap(name: string) {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
}

async function startAndPaste() {
  render(<GooglePanel />);
  await settle();
  await tap("Connect Google");
  fireEvent.change(screen.getByRole("textbox"), { target: { value: PASTED } });
  await tap("Finish");
}

const box = () => screen.getByRole<HTMLInputElement>("textbox");

beforeEach(() => {
  vi.useFakeTimers();
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  answers["api/google/status"] = status(true, false);
  answers["api/google/start"] = () => Response.json({ url: "https://accounts.google.com/x" });
  answers["api/google/finish"] = () => {
    answers["api/google/status"] = status(true, true);
    return Response.json({});
  };
  answers["api/google/check"] = () => Response.json({ calendars: 3 });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

test("asks for the configuration first", async () => {
  answers["api/google/status"] = status(false, false);
  render(<GooglePanel />);
  await settle();
  expect(screen.getByText("Add the Google client in the app's configuration.")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("Connect Google gives a safe link, the instructions and one text box", async () => {
  render(<GooglePanel />);
  await settle();
  expect(screen.queryByRole("textbox")).toBeNull();
  await tap("Connect Google");
  const link = screen.getByRole("link");
  expect(link.getAttribute("href")).toBe("https://accounts.google.com/x");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(screen.getByText(HELP)).toBeTruthy();
  expect(screen.getAllByRole("textbox")).toHaveLength(1);
});

test("sends the pasted address and shows the number of calendars", async () => {
  await startAndPaste();
  const sent = fetchMock.mock.calls.find(([url]) => url === "api/google/finish")![1]!;
  expect(sent.method).toBe("POST");
  expect(JSON.parse(String(sent.body))).toEqual({ url: PASTED });
  expect(screen.getByText("Connected. 3 calendars found.")).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("shows the server's message and keeps the pasted address", async () => {
  answers["api/google/finish"] = refuse("Google access was not allowed.");
  await startAndPaste();
  expect(screen.getByRole("alert").textContent).toBe("Google access was not allowed.");
  expect(box().value).toBe(PASTED);
});

test.each([
  ["a 401", () => new Response("401: Unauthorized", { status: 401 })],
  ["an HTML page with status 200", () => new Response("<html></html>")],
  ["a network failure", () => Promise.reject(new TypeError("Failed to fetch"))],
])("keeps the pasted address after %s", async (_name, bad) => {
  answers["api/google/finish"] = bad;
  await startAndPaste();
  expect(screen.getByRole("alert").textContent).toBe("The connection was interrupted. Try again.");
  expect(box().value).toBe(PASTED);
});

test("a failed count after connecting does not ask for the used address again", async () => {
  answers["api/google/check"] = refuse("Google cannot be reached right now. Try again.");
  await startAndPaste();
  expect(screen.getByRole("alert").textContent).toContain("cannot be reached");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.getByRole("button", { name: "Check calendars" })).toBeTruthy();
});

test("checks an existing connection, and offers to connect again when access has ended", async () => {
  answers["api/google/status"] = status(true, true);
  render(<GooglePanel />);
  await settle();
  await tap("Check calendars");
  expect(screen.getByText("Connected. 3 calendars found.")).toBeTruthy();

  answers["api/google/check"] = refuse("Google access has ended. Connect Google again.");
  answers["api/google/status"] = status(true, false);
  await tap("Check calendars");
  expect(screen.getByRole("alert").textContent).toContain("Google access has ended");
  expect(screen.queryByText(/Connected\./)).toBeNull();
  expect(screen.getByRole("button", { name: "Connect Google" })).toBeTruthy();
});

test("keeps asking for the status until the server answers", async () => {
  answers["api/google/status"] = () => new Response("401: Unauthorized", { status: 401 });
  render(<GooglePanel />);
  await settle();
  expect(screen.queryByRole("button")).toBeNull();
  answers["api/google/status"] = status(true, false);
  await settle(3);
  expect(screen.getByRole("button", { name: "Connect Google" })).toBeTruthy();
});
