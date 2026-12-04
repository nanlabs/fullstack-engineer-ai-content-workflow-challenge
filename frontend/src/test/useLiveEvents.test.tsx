import { act, cleanup, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { useLiveEvents } from "../hooks/useLiveEvents";
import { renderWithQuery } from "./helpers";

class FakeEventSource {
	static readonly CONNECTING = 0;
	static readonly CLOSED = 2;
	static instances: FakeEventSource[] = [];

	readyState = FakeEventSource.CONNECTING;
	onerror: (() => void) | null = null;
	private listeners = new Map<string, () => void>();

	constructor() {
		FakeEventSource.instances.push(this);
	}

	addEventListener(name: string, listener: () => void) {
		this.listeners.set(name, listener);
	}

	emit(name: string) {
		this.listeners.get(name)?.();
	}

	fail(readyState: number) {
		this.readyState = readyState;
		this.onerror?.();
	}

	close() {
		this.readyState = FakeEventSource.CLOSED;
	}
}

beforeEach(() => {
	FakeEventSource.instances = [];
	vi.stubGlobal("EventSource", FakeEventSource);
	vi.useFakeTimers();
});

afterEach(() => {
	cleanup();
	vi.useRealTimers();
	vi.unstubAllGlobals();
});

function Status() {
	return <p>{useLiveEvents()}</p>;
}

test("replaces a connection the browser gave up on", async () => {
	renderWithQuery(<Status />);
	const first = FakeEventSource.instances[0];

	act(() => first?.fail(FakeEventSource.CLOSED));
	expect(screen.getByText("reconnecting")).toBeDefined();
	await act(() => vi.advanceTimersByTimeAsync(1000));

	expect(FakeEventSource.instances).toHaveLength(2);
	await act(async () => FakeEventSource.instances[1]?.emit("ready"));
	expect(screen.getByText("live")).toBeDefined();
});

test("leaves retrying to the browser while it is still trying", async () => {
	renderWithQuery(<Status />);

	act(() => FakeEventSource.instances[0]?.fail(FakeEventSource.CONNECTING));
	await act(() => vi.advanceTimersByTimeAsync(30_000));

	expect(FakeEventSource.instances).toHaveLength(1);
});

test("refetches when told something changed", async () => {
	const client = renderWithQuery(<Status />);
	const invalidate = vi.spyOn(client, "invalidateQueries");

	await act(async () => FakeEventSource.instances[0]?.emit("change"));

	expect(invalidate).toHaveBeenCalled();
});
