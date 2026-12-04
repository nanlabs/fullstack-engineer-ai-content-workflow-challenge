import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import type { ContentDetail } from "../api/types";

export function contentDetail(
	overrides: Partial<ContentDetail> = {},
): ContentDetail {
	return {
		id: "piece-1",
		campaign_id: "campaign-1",
		kind: "headline",
		name: "Hero",
		brief: "A bottle.",
		locale: "en-US",
		source_piece_id: null,
		review_state: "reviewed",
		version: 2,
		updated_at: "2026-12-04T10:00:00Z",
		headline: "Stay cold",
		busy: false,
		source_changed: false,
		last_error: null,
		campaign: {
			id: "campaign-1",
			name: "Launch",
			brief: "Launch it.",
			brand_voice: null,
			source_locale: "en-US",
			created_at: "2026-12-04T10:00:00Z",
		},
		allowed_actions: ["edit", "approve", "reject"],
		versions: [
			{
				id: "version-1",
				number: 1,
				headline: "Stay cold",
				body: "All day.",
				origin: "human",
				generation_id: null,
				source_version_id: null,
				analysis: null,
				localization: null,
				created_at: "2026-12-04T10:00:00Z",
			},
		],
		generations: [],
		review_events: [],
		source: null,
		translations: [],
		...overrides,
	};
}

/** A stand-in API: `GET` returns `server.content`, writes are recorded. */
export function stubApi(content: ContentDetail) {
	const server = {
		content,
		writes: [] as { method: string; url: string; body: unknown }[],
		writeResponse: () => Response.json(server.content),
	};
	vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
		if (url === "/api/providers")
			return Response.json({ default: "fake", providers: [] });
		if ((init.method ?? "GET") === "GET") return Response.json(server.content);
		server.writes.push({
			method: init.method ?? "GET",
			url,
			body: JSON.parse(String(init.body)),
		});
		return server.writeResponse();
	});
	return server;
}

export function renderWithQuery(ui: React.ReactNode) {
	const client = new QueryClient({
		defaultOptions: { queries: { retry: false } },
	});
	render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
	return client;
}
